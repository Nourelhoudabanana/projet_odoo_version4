from odoo import models, fields, api

class PaymentAlert(models.Model):
    _name = 'payment.alert'
    _description = 'Alertes de paiement'
    _rec_name = 'title'

    title = fields.Char(string="Titre", required=True)
    description = fields.Text(string="Description")
    date = fields.Date(string="Date", default=fields.Date.today)
    invoice_id = fields.Many2one('account.move', string="Facture")
    partner_id = fields.Many2one('res.partner', string="Client")
    amount_due = fields.Float(string="Montant dû")
    alert_type = fields.Selection([
        ('overdue', 'Facture en retard'),
        ('reminder', 'Rappel'),
    ], string="Type")
    state = fields.Selection([
        ('new', 'Nouvelle'),
        ('read', 'Lue'),
        ('resolved', 'Résolue'),
    ], default='new')

    def action_mark_read(self):
        self.state = 'read'

    def action_resolve(self):
        self.state = 'resolved'