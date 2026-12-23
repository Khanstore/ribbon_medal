from collections import defaultdict


from odoo import _, api, models
from odoo.exceptions import AccessError, UserError


def _recipe_signature(node):
    return node['product'], node['uom'], tuple(sorted(
        (child['qty'], _recipe_signature(child)) for child in node['children']))


def _assemblies(node, result):
    for child in node['children']:
        if child['children']:
            result[child['product']] = child
            _assemblies(child, result)


def _group(groups, node, instructions='', variant_id=None):
    key = _recipe_signature(node), instructions
    return groups.setdefault(key, {
        'name': node['name'], 'uom': node['uom'], 'required': 0.0, 'stock': 0.0,
        'made': 0.0, 'make': 0.0, 'waiting': 0.0, 'recipients': [], 'instructions': instructions,
        'variant_id': variant_id or node['product'],
    })


def _add_material(materials, product_id, uom_id, name, quantity, reserved=0):
    row = materials.setdefault((product_id, uom_id), {
        'product_id': product_id, 'uom': uom_id, 'name': name, 'required': 0.0, 'reserved': 0.0,
    })
    row['required'] += quantity
    row['reserved'] += min(quantity, reserved)


def _display_qty(quantity):
    return ('%.8f' % quantity).rstrip('0').rstrip('.') if quantity else '0'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_print_rm_production_list(self):
        self.ensure_one()
        self._check_rm_production_report(self.order_line)
        return self.env.ref('ribbon_medal.action_report_rm_production_list').report_action(self)

    def _check_rm_production_report(self, lines):
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group('ribbon_medal.group_rm_sales'):
            raise AccessError(_('Rack Sales access is required to print this production list.'))
        self.check_access('read')
        lines.check_access('read')
        if self.state != 'sale' or not lines.filtered(lambda line: line.rack_type and not line.rm_cancelled and line.rm_snapshot):
            raise UserError(_('Confirm at least one rack line before printing the production list.'))

    def _rm_production_page(self, lines, bulk=None):
        self._check_rm_production_report(lines)
        finished, assemblies, materials = {}, {}, {}
        planning = 0
        held = 0
        for line in lines.filtered(lambda item: item.rack_type and not item.rm_cancelled):
            snapshot = line.rm_snapshot
            if not snapshot or not snapshot.get('tree'):
                held += 1
                continue
            root = snapshot['tree']
            assembly_nodes = {}
            _assemblies(root, assembly_nodes)
            notes = [snapshot.get('instructions')]
            if line.rack_type == 'ribbon':
                notes.insert(0, snapshot.get('pin_name'))
            group = _group(finished, root, ' · '.join(filter(None, notes)), snapshot.get('base_product'))
            if line.rack_type == 'ribbon':
                group['fastening'] = snapshot.get('pin_name') or ''
            if 'details' not in group:
                group['details'] = line._rm_print_rack_details()
                group['medal_details'] = line.rack_type in ('tunic_medal', 'meskit_medal')
            row = line.rm_bulk_line_id
            person = line.person_id
            rank = snapshot.get('person_rank', person.rank_id.name) or ''
            bp = snapshot.get('person_bp', person.id_number) or ''
            name = snapshot.get('person_name') or person.display_name or ''
            label = ' '.join(part for part in (rank, name) if part)
            if bp:
                label = '%s (%s)' % (label, bp)
            group['recipients'].append({
                'serial': row.serial if row else '', 'name': label, 'quantity': line.product_uom_qty,
            })
            group['required'] += line.product_uom_qty
            if line.rm_started:
                self._rm_report_started(line, group, assembly_nodes, assemblies, materials)
            else:
                planning += 1
                if line.rm_supply_mode == 'stock':
                    group['waiting'] += line.product_uom_qty
                else:
                    allocated = line._rm_allocated_racks() if line.rm_supply_mode == 'mixed' else 0
                    group['stock'] += allocated
                    remaining = line.product_uom_qty - allocated
                    group['make'] += remaining
                    if remaining:
                        tree = line._rm_preview_manufacturing_tree()
                        if allocated:
                            # Preview tree already holds absolute component quantities.
                            stack = [tree]
                            while stack:
                                node = stack.pop()
                                node['qty'] *= remaining / line.product_uom_qty
                                stack.extend(node['children'])
                        self._rm_report_planned(tree, assembly_nodes, assemblies, materials)
        designs = [*finished.values(), *assemblies.values()]
        products = self.env['product.product'].browse(list({row['variant_id'] for row in designs})).exists()
        variants = {product.id: product.product_template_attribute_value_ids.mapped('name') for product in products}
        for row in designs:
            # Odoo omits an attribute from the display name when it has only one value.
            labels = [name for name in variants.get(row['variant_id'], ()) if name and name not in row['name']]
            if labels:
                row['name'] = '%s (%s)' % (row['name'], ', '.join(labels))
        categories = self._rm_material_sections(materials)
        units = self.env['uom.uom'].browse(list({
            row['uom'] for row in [*designs, *materials.values()]
        })).exists()
        finished_rows = sorted(finished.values(), key=lambda row: (row['name'], row['instructions']))
        for number, row in enumerate(finished_rows, start=1):
            row['serial'] = number
        recipients = [dict(recipient, rack_serial=row['serial'], rack_name=row['name'] + (
                          ' · ' + row['fastening'] if row.get('fastening') and row['fastening'] not in row['name'] else ''))
                      for row in finished_rows for recipient in row['recipients']]
        def list_serial(recipient):
            serial = (recipient['serial'] or '').strip()
            if serial.isdecimal():
                return (0, int(serial))
            return (1 if serial else 2, serial.casefold())

        return {
            'recipients': sorted(recipients, key=list_serial),
            'order': self, 'bulk': bulk, 'planning': planning, 'held': held,
            'finished': finished_rows,
            'assemblies': sorted(assemblies.values(), key=lambda row: row['name']),
            'materials': categories, 'units': {unit.id: unit.name for unit in units},
            'qty': _display_qty,
        }

    def _rm_report_planned(self, tree, nodes, assemblies, materials):
        for child in tree['children']:
            if child['qty'] <= 0:
                continue
            if child['children']:
                assembly = _group(assemblies, nodes[child['product']])
                assembly['required'] += child['qty']
                assembly['make'] += child['qty']
                self._rm_report_planned(child, nodes, assemblies, materials)
            else:
                _add_material(materials, child['product'], child['uom'], child['name'], child['qty'])

    def _rm_report_started(self, line, finished, nodes, assemblies, materials):
        productions = line.rm_production_ids.filtered(lambda mo: mo.state != 'cancel')
        owned = productions.filtered(lambda mo: mo.rm_order_line_id == line)
        manufactured = defaultdict(lambda: [0.0, 0.0])
        units = self.env['uom.uom']
        root = line.rm_snapshot['tree']
        for mo in productions:
            node = root if mo.product_id.id == root['product'] else nodes.get(mo.product_id.id)
            if node:
                qty = mo.product_uom_id._compute_quantity(mo.product_qty, units.browse(node['uom']), round=False)
                if mo.state == 'done':
                    finished_moves = mo.move_finished_ids.filtered(lambda move: move.state == 'done' and move.product_id == mo.product_id)
                    actual = sum(move.product_uom._compute_quantity(move.quantity, units.browse(node['uom']), round=False)
                                 for move in finished_moves)
                    manufactured[mo.product_id.id][1] += actual
                else:
                    manufactured[mo.product_id.id][0] += qty
        open_qty, made_qty = manufactured[root['product']]
        if line.rm_batch_make_qty:
            batch_qty = open_qty + made_qty
            if batch_qty:
                open_qty, made_qty = (qty * line.rm_batch_make_qty / batch_qty for qty in (open_qty, made_qty))
        finished['make'] += open_qty
        finished['made'] += made_qty
        delivery = line.rm_move_ids.filtered(lambda move: move.sale_line_id == line and move.state != 'cancel'
                                            and move.picking_id.picking_type_code == 'outgoing')
        allocated = sum(move.product_uom._compute_quantity(move.quantity, units.browse(root['uom']), round=False)
                        for move in delivery)
        residual = max(0, line.product_uom_qty - open_qty - made_qty)
        stock = min(residual, max(0, allocated - made_qty))
        finished['stock'] += stock
        finished['waiting'] += residual - stock
        required = defaultdict(float)
        for move in owned.move_raw_ids.filtered(lambda move: move.state != 'cancel'):
            product_id = move.product_id.id
            if product_id in nodes:
                node = nodes[product_id]
                required[product_id] += move.product_uom._compute_quantity(
                    move.product_uom_qty, units.browse(node['uom']), round=False)
            elif move.state != 'done' and move.raw_material_production_id.state != 'done':
                product = move.product_id
                qty = move.product_uom._compute_quantity(move.product_uom_qty, product.uom_id, round=False)
                reserved = move.product_uom._compute_quantity(move.quantity, product.uom_id, round=False)
                _add_material(materials, product_id, product.uom_id.id, product.display_name, qty, reserved)
        for product_id, quantity in required.items():
            assembly = _group(assemblies, nodes[product_id])
            open_qty, made_qty = manufactured[product_id]
            assembly['required'] += quantity
            assembly['make'] += open_qty
            assembly['made'] += made_qty
            assembly['stock'] += max(0, quantity - open_qty - made_qty)

    def _rm_material_sections(self, materials):
        if not materials:
            return []
        products = self.env['product.product'].browse(list({pid for pid, _uid in materials})).exists()
        templates = products.product_tmpl_id
        decorations = self.env['rm.decoration'].with_context(active_test=False)
        ribbons = set(decorations.search([
            ('ribbon_product_tmpl_id', 'in', templates.ids)]).ribbon_product_tmpl_id.ids)
        medals = set(decorations.search([
            ('medal_product_tmpl_id', 'in', templates.ids)]).medal_product_tmpl_id.ids)
        rules = self.env['rm.set.template.component'].search([('default_product_id', 'in', templates.ids)])
        ribbons.update(rules.filtered(lambda rule: rule.category_id.code == 'RIBBON').default_product_id.ids)
        medals.update(rules.filtered(lambda rule: rule.category_id.code == 'MEDAL').default_product_id.ids)
        products = products.with_context({}, allowed_company_ids=[self.company_id.id],
            location=self.warehouse_id.lot_stock_id.id)
        by_product = {product.id: product for product in products}
        normalized = {}
        for row in materials.values():
            product = by_product.get(row['product_id'])
            unit = self.env['uom.uom'].browse(row['uom'])
            quantity = row['required']
            reserved = row['reserved']
            if product and unit.category_id == product.uom_id.category_id:
                quantity = unit._compute_quantity(quantity, product.uom_id, round=False)
                reserved = unit._compute_quantity(reserved, product.uom_id, round=False)
                unit = product.uom_id
            _add_material(normalized, row['product_id'], unit.id, row['name'], quantity, reserved)
        materials.clear()
        materials.update(normalized)
        devices = set(self.env['rm.attachment'].with_context(active_test=False).search([
            ('device_product_tmpl_id', 'in', templates.ids)]).device_product_tmpl_id.ids)
        sections = {'ribbon': [], 'medal': [], 'attachment': [], 'accessory': []}
        for row in sorted(materials.values(), key=lambda item: (item['name'], item['uom'])):
            product = by_product.get(row['product_id'])
            template_id = product.product_tmpl_id.id if product else False
            section = ('attachment' if template_id in devices else 'ribbon' if template_id in ribbons
                       else 'medal' if template_id in medals else 'accessory')
            uom = self.env['uom.uom'].browse(row['uom'])
            row['shortage'] = None
            if product and product.is_storable and product.uom_id.category_id == uom.category_id:
                free = product.uom_id._compute_quantity(product.free_qty, uom, round=False)
                row['shortage'] = max(0, row['required'] - row['reserved'] - max(0, free))
            else:
                row['stock_note'] = _('Untracked inventory') if product and not product.is_storable else _('Check inventory unit')
            sections[section].append(row)
        return [(label, sections[key]) for key, label in (
            ('ribbon', _('Ribbons')), ('medal', _('Medals')), ('attachment', _('Attachments')), ('accessory', _('Accessories and Other Materials')))
            if sections[key]]


class RibbonBulkOrder(models.Model):
    _inherit = 'rm.bulk.order'

    def action_print_rm_production_list(self):
        self.ensure_one()
        self.check_access('read')
        if not self._rm_confirmed_report_orders():
            raise UserError(_('Confirm a rack quotation before printing the production list.'))
        return self.env.ref('ribbon_medal.action_report_rm_bulk_production_list').report_action(self)

    def _rm_confirmed_report_orders(self):
        self.ensure_one()
        return (self.sale_order_id | self.quotation_ids).filtered(lambda order: order.state == 'sale'
            and order.order_line.filtered(lambda line: line.rm_bulk_line_id.bulk_id == self
                and line.rack_type and not line.rm_cancelled and line.rm_snapshot))


class ProductionListReport(models.AbstractModel):
    _name = 'report.ribbon_medal.report_rm_production_list'
    _description = 'Rack Production and Materials Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        orders = self.env['sale.order'].browse(docids).exists()
        return {'pages': [order._rm_production_page(order.order_line) for order in orders]}


class BulkProductionListReport(models.AbstractModel):
    _name = 'report.ribbon_medal.report_rm_bulk_production_list'
    _description = 'Bulk Rack Production and Materials Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        bulks = self.env['rm.bulk.order'].browse(docids).exists()
        bulks.check_access('read')
        return {'pages': [order._rm_production_page(
            bulk.line_ids.sale_line_ids.filtered(lambda line: line.order_id == order), bulk)
            for bulk in bulks for order in bulk._rm_confirmed_report_orders()]}
