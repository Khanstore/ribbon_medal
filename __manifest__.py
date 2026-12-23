{
    'name': 'Ribbon Medal - Personnel Decorations',
    'version': '18.0.2.7.83',
    'category': 'Human Resources',
    'summary': 'Professional personnel awards, ribbon and medal rack design, production and fulfillment',
    'description': """
Ribbon Medal
============
Manage personnel (is_person on res.partner directly - no separate model),
organizational forces, ranks, decoration acquisition rules, and decorations
(ribbons/medals).

Features
--------
* Personnel records independent of the hr module.
* Forces / branches of service and rank hierarchy.
* Decoration (Ribbon/Medal) catalogue with seniority-based precedence.
* Automatic seniority-based sorting of obtained awards.
* Interactive "Ribbon Rack" OWL widget: displays obtained decorations in a
  4-column grid, filled starting bottom-right toward top-left in order of
  seniority precedence.
""",
    'author': 'SM Ashraf',
    'license': 'LGPL-3',
    'depends': ['base', 'sale', 'sale_stock', 'stock', 'mail','website_sale','purchase' ,'product', 'mrp'],
    'data': [
        'security/ribbon_medal_security.xml',
        'security/ir.model.access.csv',
        # 'data/ribbon_medal_data.xml',  # Rule categories load from rm.rules.category.csv.
        'data/product_attribute_data.xml',
        'data/rm.forces.csv',
        'data/rm_bcs_batch_data.xml',
        'data/rm_attachment_data.xml',
        'data/rm.decoration.csv',
        'data/rm_decoration_noupdate.xml',
        'data/rm.rules.category.csv',

        'data/rm.prb.csv',
        # 'data/rm.ranks.csv',
        'data/ribbon_medal_ranks.xml',
        'data/force_unit_data.xml',
        'data/rm_manufacturing_data.xml',
        'data/rm_set_template_data.xml',
        'data/rm_medal_set_data.xml',

        'views/res_partner_views.xml',
        'views/rm_ranks_views.xml',
        'views/rm_bcs_batch.xml',
        'views/rm_attachment_views.xml',
        'views/rm_decoration_views.xml',
        'views/personal_award.xml',
        'views/mission_posting.xml',
        'views/excluded_award.xml',
        'views/prb.xml',
        'views/rm_rules_category_views.xml',
        'views/rm_acquisition_views.xml',
        'views/rm_acquisition_custom_views.xml',
        'views/rm_unit_views.xml',
        'views/rm_unit_category_views.xml',
        'views/rm_forces_views.xml',
        'views/rm_set_template_views.xml',
        'wizard/rm_person_search_wizard_views.xml',
        'wizard/rm_sale_line_person_wizard_views.xml',
        'wizard/rm_partner_to_person_wizard_views.xml',
        'views/rm_set_order_views.xml',
        'wizard/rm_set_order_mo_wizard_views.xml',
        'views/rm_rack_line_views.xml',
        'views/rm_rack_product_views.xml',
        'views/rm_medal_part_views.xml',
        'views/rm_medal_rack_views.xml',
        'views/sale_order_views.xml',
        'views/mrp_production_views.xml',
        'wizard/rm_mo_completion_views.xml',
        'views/stock_picking_views.xml',
        'report_rack_order.xml',
        'views/ribbon_medal_menus.xml',
        'data/rm_fastening.xml',
        'views/rm_point_rates.xml',
        'views/rm_order_workflow_views.xml',
        'wizard/rm_material_uom_wizard_views.xml',
        'report_rm_production_list.xml',
        'wizard/rm_bulk_order_import_views.xml',
        'views/rm_bulk_order_views.xml',
        'report_rm_bulk_summaries.xml',
        'wizard/rm_reservation_views.xml',
        'views/rm_website_order_views.xml',
        'views/website_showcase.xml',
        'views/rm_control.xml',
        'views/rm_image_library.xml',
        'data/load_point_rates.xml',  # data/point_rates.csv has custom headers
        'views/rm_checkout.xml',
        'views/rm_people.xml',
        'views/rm_audit.xml',
        "views/rm_insights.xml",
    ],
    'assets': {
        'web.assets_frontend': [
            'ribbon_medal/static/src/website/showcase.css',
            'ribbon_medal/static/src/website/showcase.js',
        ],
        'web.assets_backend': [
            'ribbon_medal/static/src/css/decoration_cards.css',
            'ribbon_medal/static/src/js/rm_control.js',
            'ribbon_medal/static/src/xml/rm_control.xml',
            'ribbon_medal/static/src/scss/rm_control.scss',
            'ribbon_medal/static/src/js/rack_ledger.js',
            'ribbon_medal/static/src/js/rm_reservation_stock.js',
            'ribbon_medal/static/src/js/rm_edit_rack_person.js',
            'ribbon_medal/static/src/xml/rm_reservation_stock.xml',
            'ribbon_medal/static/src/scss/ribbon_rack.scss',
            'ribbon_medal/static/src/js/ribbon_rack.js',
            'ribbon_medal/static/src/xml/ribbon_rack.xml',
            'ribbon_medal/static/src/scss/medal_rack.scss',
            'ribbon_medal/static/src/js/medal_rack.js',
            'ribbon_medal/static/src/xml/medal_rack.xml',
            'ribbon_medal/static/src/js/custom_rack.js',
            'ribbon_medal/static/src/js/rm_person_result_select.js',
            'ribbon_medal/static/src/xml/rm_person_result_select.xml',
            'ribbon_medal/static/src/js/rm_live_search.js',
            'ribbon_medal/static/src/js/rm_bulk_prepare.js',
            'ribbon_medal/static/src/xml/rm_bulk_prepare.xml',
            'ribbon_medal/static/src/xml/rm_live_search.xml',
            'ribbon_medal/static/src/scss/res_partner_personnel.scss',
        ],
    },

    'installable': True,
    'application': True,
    'auto_install': False,
}
