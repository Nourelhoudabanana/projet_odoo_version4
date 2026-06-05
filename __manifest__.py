{
    'name': 'Projet Fin Etude - Gestion des Encaissements',
    'version': '1.0',
    'category': 'Accounting',
    'summary': 'Gestion des encaissements, suivi des paiements clients',
    'depends': ['account', 'mail'],

    
    'data': [
        'security/groups.xml',
        'security/ir.model.access.csv',
        'security/record_rules.xml',
        
        'data/sequence_data.xml',
        'data/cron_data.xml',
        
        'views/payment_views.xml',
        # 'views/supplier_payment_views.xml',  ← COMMENTÉ (plus utilisé)
        'views/dashboard_views.xml',
        'views/cash_flow_views.xml',
        'views/reconciliation_views.xml',
        'views/payment_alert_views.xml',
        # 'views/wizard_views.xml',  ← COMMENTÉ
        'views/transaction_history_views.xml',
        'views/client_balance_views.xml',
        'views/client_sales_views.xml',
        'views/invoice_views.xml',
        # 'views/traceability_views.xml',  ← COMMENTÉ
        
        'reports/encaissement_report_templates.xml',
        'reports/payment_report.xml',
        
        'views/menu.xml',
    ],
    
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}