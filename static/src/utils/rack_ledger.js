/** @odoo-module **/

import { onWillDestroy, useEnv, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/**
 * Shared INSTANT, client-side replica of rm.acquisition's SQL view -
 * see that model's own docstring in rm_acquisition.py for the
 * authoritative rules being mirrored here. Used by both the Ribbon
 * Rack and Medal Rack widgets so a change to a Personal Award,
 * Mission, the person's Force, or their Service Confirmation Date is
 * reflected on both racks immediately - no Save needed.
 *
 * WHY THIS EXISTS: rm.acquisition is a read-only PostgreSQL VIEW, so
 * its rows only ever reflect committed data - editing the Award/
 * Mission tabs on an open, unsaved form has no effect on it until the
 * record is actually saved. To get instant feedback, the same merge/
 * filter/sort logic that view's SQL implements is replicated here in
 * JavaScript, fed by the form's own live (possibly unsaved) Personal
 * Award / Mission rows plus a small RPC (res.person.
 * get_rack_widget_context) for the two pieces that can't be read off
 * the open form: the Seniority/Batch rm.prb rules for this person's
 * Force, and this person's active award exclusions.
 *
 * MAINTENANCE WARNING: kept in sync with rm.acquisition's SQL view BY
 * HAND. If that view's logic changes (models/rm_acquisition.py), this
 * must change too.
 */

/**
 * Full elapsed years between `dateStr` (YYYY-MM-DD) and today, using
 * the same calendar-based (not 365-day) rule Postgres' age() function
 * - and this module's own res.person._compute_service_age - both use.
 * @param {string|false} dateStr
 * @returns {number|null} null when dateStr is falsy.
 */
export function fullYearsSince(dateStr, retirementDate) {
    if (!dateStr) {
        return null;
    }
    const today = new Date().toISOString().slice(0, 10);
    const end = retirementDate && retirementDate < today ? retirementDate : today;
    return Number(end.slice(0, 4)) - Number(dateStr.slice(0, 4))
        - Number(end.slice(5) < dateStr.slice(5));
}

/** Many2one values on record.data are [id, label] or falsy - unwrap. */
export function many2oneId(value) {
    if (!value) {
        return false;
    }
    return Array.isArray(value) ? value[0] : value;
}

/**
 * Builds the merged, exclusion-filtered ledger - NOT sorted, and NOT
 * filtered by is_ribbon/is_medal (each widget does that itself, same
 * as before this change). Mirrors rm.acquisition's UNION ALL of
 * Personal Awards + Missions + Seniority + Batch, then its exclusion
 * NOT EXISTS filter.
 *
 * @param {Object} params
 * @param {Array} params.personalRows - raw .data of each
 *   personal_award_ledger_ids record (prb_id, award_year,
 *   attachment_id, active, add_to_big_medal, add_to_mini_medal).
 * @param {Array} params.missionRows - same shape, keyed by prb_id

 * @param {Object} params.prbAttrs - {prbId: {...display attrs...}},
 *   from get_rack_widget_context.
 * @param {Array} params.seniorityRules - from get_rack_widget_context.
 * @param {Array} params.batchRules - from get_rack_widget_context.
 * @param {Array} params.excludedDecorationIds - from
 *   get_rack_widget_context.
 * @param {string|false} params.serviceConfirmationDate - YYYY-MM-DD.
 * @returns {Array} of {source, award_id, year, note, attachment_id,
 *   add_to_big_medal, add_to_mini_medal, name, sequence, is_ribbon,
 *   is_medal, has_ribbon_image, has_medal_image}.
 */
export function computeMergedLedger({
    personalRows, missionRows, prbAttrs, seniorityRules, batchRules,
    excludedDecorationIds, serviceConfirmationDate, retirementDate,
}) {
    const excluded = new Set(excludedDecorationIds || []);
    const isExcluded = (attrs) =>
        !!attrs && (
            (attrs.ribbon_decoration_id && excluded.has(attrs.ribbon_decoration_id)) ||
            (attrs.medal_decoration_id && excluded.has(attrs.medal_decoration_id))
        );

    const rows = [];

    const pushDirectRows = (sourceRows, awardField, source) => {
        for (const row of sourceRows || []) {
            if (row.active === false) {
                continue; // WHERE pa.active IS TRUE
            }
            const awardId = many2oneId(row[awardField]);
            if (!awardId) {
                continue; // WHERE pa.prb_id IS NOT NULL
            }
            const attrs = prbAttrs[awardId];
            if (!attrs || isExcluded(attrs)) {
                continue;
            }
            rows.push({
                source,
                year: row.award_year || false,
                note: row.note || false,
                attachment_id: many2oneId(row.attachment_id) || attrs.default_attachment_id || false,
                // COALESCE(..., TRUE): an unset/false value still defaults to TRUE.
                add_to_ribbon: row.add_to_ribbon !== false,
                add_to_big_medal: row.add_to_big_medal !== false,
                add_to_mini_medal: row.add_to_mini_medal !== false,
                ...attrs,
                award_id: awardId,
            });
        }
    };
    pushDirectRows(personalRows, "prb_id", "personal");
    pushDirectRows(missionRows, "prb_id", "mission");

    const years = fullYearsSince(serviceConfirmationDate, retirementDate);
    if (years !== null) {
        for (const rule of seniorityRules || []) {
            if (years < rule.service_age || isExcluded(rule)) {
                continue;
            }
            rows.push({
                source: "seniority", year: false, note: false,
                attachment_id: rule.default_attachment_id || false,
                add_to_big_medal: true, add_to_mini_medal: true,
                ...rule, award_id: rule.id,
            });
        }
        for (const rule of batchRules || []) {
            if (serviceConfirmationDate >= rule.starting_date ||
                (retirementDate && rule.starting_date > retirementDate) || isExcluded(rule)) {
                continue;
            }
            rows.push({
                source: "batch", year: false, note: false,
                attachment_id: rule.default_attachment_id || false,
                add_to_big_medal: true, add_to_mini_medal: true,
                ...rule, award_id: rule.id,
            });
        }
    }

    return rows;
}

// Share pending requests only. Never reuse a previous form's completed response.
const pendingByService = new WeakMap();

function fetchContext(services, key, args) {
    const { orm, notification } = services;
    if (!pendingByService.has(orm)) {
        pendingByService.set(orm, new Map());
    }
    const pending = pendingByService.get(orm);
    if (!pending.has(key)) {
        const request = orm.call("res.partner", "get_rack_widget_context", args)
            .catch(() => {
                notification.add(_t("Live preview unavailable. Reload to refresh the saved rack."), {
                    type: "warning",
                });
                return null;
            })
            .finally(() => pending.delete(key));
        pending.set(key, request);
    }
    return pending.get(key);
}

export function useRackLedgerContext(getPersonId, getForceId, getPrbIds) {
    const { services } = useEnv();
    const state = useState({
        readyKey: null, prbAttrs: {}, seniorityRules: [], batchRules: [], excludedDecorationIds: [],
    });
    let lastKey = null;
    onWillDestroy(() => { lastKey = null; });

    const ensureFresh = () => {
        const force = getForceId() || false;
        const ids = [...getPrbIds()].sort((a, b) => a - b);
        const args = [getPersonId() || false, force, ids];
        const key = JSON.stringify(args);
        if (key !== lastKey) {
            lastKey = key;
            const request = force || ids.length ? fetchContext(services, key, args) : Promise.resolve({});
            request.then((result) => {
                if (!result || key !== lastKey) {
                    return;
                }
                Object.assign(state, {
                    prbAttrs: result.prb_attrs || {},
                    seniorityRules: result.seniority_rules || [],
                    batchRules: result.batch_rules || [],
                    excludedDecorationIds: result.excluded_decoration_ids || [],
                    readyKey: key,
                });
            });
        }
        return state.readyKey === key;
    };
    return { state, ensureFresh };
}

/** Shared fieldDependencies declaration - see ribbon_rack.js / medal_rack.js. */
export const RACK_LEDGER_FIELD_DEPENDENCIES = [
    {
        name: "personal_award_ledger_ids", type: "one2many", relation: "rm.personal.acquisition",
        fields: [
            { name: "prb_id", type: "many2one", relation: "rm.prb" },
            { name: "award_year", type: "integer" },
            { name: "note", type: "char" },
            { name: "attachment_id", type: "many2one", relation: "rm.attachment" },
            { name: "active", type: "boolean" },
            { name: "add_to_ribbon", type: "boolean" },
            { name: "add_to_big_medal", type: "boolean" },
            { name: "add_to_mini_medal", type: "boolean" },
        ],
    },
    {
        name: "mission_ledger_ids", type: "one2many", relation: "rm.personal.acquisition",
        fields: [
            { name: "prb_id", type: "many2one", relation: "rm.prb" },
            { name: "award_year", type: "integer" },
            { name: "note", type: "char" },
            { name: "attachment_id", type: "many2one", relation: "rm.attachment" },
            { name: "active", type: "boolean" },
            { name: "add_to_ribbon", type: "boolean" },
            { name: "add_to_big_medal", type: "boolean" },
            { name: "add_to_mini_medal", type: "boolean" },
        ],
    },
    { name: "force_id", type: "many2one", relation: "rm.forces" },
    { name: "service_confirmation_date", type: "date" },
    { name: "retirement_date", type: "date" },
];

/** Shared field-reading helpers - see ribbon_rack.js / medal_rack.js. */
export function getO2mRows(record, fieldName) {
    const value = record.data[fieldName];
    return ((value && value.records) || []).map((r) => r.data);
}

export function getServiceConfirmationDate(record) {
    const value = record.data.service_confirmation_date;
    // Date fields on record.data are Luxon DateTime objects (or false).
    return value ? value.toFormat("yyyy-MM-dd") : false;
}

export function getReferencedPrbIds(personalRows, missionRows) {
    const ids = new Set();
    for (const row of personalRows) {
        const id = many2oneId(row.prb_id);
        if (id) {
            ids.add(id);
        }
    }
    for (const row of missionRows) {
        const id = many2oneId(row.prb_id);
        if (id) {
            ids.add(id);
        }
    }
    return ids;
}
