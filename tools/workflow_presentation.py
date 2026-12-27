"""Escaped, read-only stock panels with native keyboard-accessible disclosure."""

from markupsafe import Markup


def render_rack_stock_summary(warehouse, rows, headings, note):
    header = Markup('').join(Markup('<th scope="col">%s</th>') % heading for heading in headings)
    body = []
    for label, detail, required, figures, own in rows:
        on_hand, free, reserved, waiting = figures
        own_note = Markup('<small class="d-block text-muted">%s</small>') % own if own else ''
        body.append(
            Markup(
                '<tr><th scope="row" title="%s">%s</th><td>%s</td><td>%s</td>'
                '<td class="fw-semibold">%s</td><td>%s%s</td><td>%s</td></tr>'
            )
            % (detail, label, required, on_hand, free, reserved, own_note, waiting)
        )
    return Markup(
        '<div class="text-muted small mb-1">%s</div><div class="table-responsive">'
        '<table class="table table-sm o_rm_rack_stock_table"><thead><tr>%s</tr></thead>'
        '<tbody>%s</tbody></table></div><p class="small text-muted mb-2">%s</p>'
    ) % (warehouse, header, Markup('').join(body), note)


def render_stock_panels(items, commitments):
    assemblies, materials = [], []
    for item in items:
        row = Markup(
            '<tr><td>%s</td><td>%s</td><td>%.2f</td><td>%.2f</td><td>%.2f</td><td>%.2f</td><td>%.2f</td><td>%s</td></tr>'
        ) % (
            item['name'],
            item['unit'],
            item['required'],
            item['on_hand'],
            item['reserved'],
            item['available'],
            item['shortage'],
            item['status'],
        )
        (assemblies if item['assembly'] else materials).append(row)

    def table(rows):
        return Markup(
            '<table class="table table-sm"><thead><tr><th>Item</th><th>Unit</th><th>Required</th><th>On hand</th><th>Reserved</th><th>Available</th><th>Shortage</th><th>Status</th></tr></thead><tbody>%s</tbody></table>'
        ) % Markup('').join(rows)

    folded = Markup('')
    if materials:
        folded = Markup(
            '<details class="rm-stock-materials border rounded p-2 my-2"><summary class="fw-bold" style="cursor:pointer">Materials and accessories (%s items) — expand</summary><div class="table-responsive mt-2">%s</div></details>'
        ) % (len(materials), table(materials))
    orders = Markup('').join(Markup('<li>%s — %s — %s — %s</li>') % tuple(row) for row in commitments)
    return Markup(
        '<p>Live warehouse quantities. Assemblies and their materials are separate alternatives; do not add their quantities together. Shortages do not block quotations.</p><div class="table-responsive">%s</div>%s<h4>Orders awaiting fulfillment</h4><ul>%s</ul>'
    ) % (table(assemblies), folded, orders)
