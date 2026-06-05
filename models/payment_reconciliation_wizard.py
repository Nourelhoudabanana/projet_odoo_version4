from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PaymentRegisterWizard(models.TransientModel):
    _name = 'payment.register.wizard'
    _description = "Wizard d'enregistrement de paiement"

    invoice_ids = fields.Many2many('account.move', string="Factures", required=True)
    amount = fields.Float(string="Montant à payer", required=True)
    payment_method = fields.Selection([
        ('cash', 'Espèces'),
        ('check', 'Chèque'),
        ('bank', 'Virement Bancaire'),
    ], string="Mode de paiement", required=True, default='bank')
    payment_date = fields.Date(string="Date de paiement", default=fields.Date.today, required=True)
    check_number = fields.Char(string="Numéro de chèque")
    bank_reference = fields.Char(string="Référence bancaire")
    
    @api.onchange('invoice_ids')
    def _onchange_invoice_ids(self):
        if self.invoice_ids:
            total = sum(self.invoice_ids.mapped('amount_residual'))
            self.amount = total
    
    def action_register_payment(self):
        if self.amount <= 0:
            raise UserError(_("Le montant doit être supérieur à 0"))
        
        total_due = sum(self.invoice_ids.mapped('amount_residual'))
        if self.amount > total_due:
            raise UserError(_("Le montant du paiement dépasse le total dû"))
        
        # Créer le paiement dans account.payment
        payment_vals = {
            'partner_id': self.invoice_ids[0].partner_id.id if self.invoice_ids else False,
            'amount': self.amount,
            'date': self.payment_date,
            'partner_type': 'customer',
            'payment_type': 'inbound',
            'payment_method_line_id': self._get_payment_method(),
            'ref': f"Paiement - {self.payment_date}",
        }
        
        payment = self.env['account.payment'].create(payment_vals)
        payment.action_post()
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Paiement créé',
            'res_model': 'account.payment',
            'res_id': payment.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def _get_payment_method(self):
        """Récupère la méthode de paiement correspondante"""
        method_name = ''
        if self.payment_method == 'cash':
            method_name = 'Espèces'
        elif self.payment_method == 'check':
            method_name = 'Chèque'
        elif self.payment_method == 'bank':
            method_name = 'Virement'
        
        method = self.env['account.payment.method.line'].search([
            ('name', 'ilike', method_name),
            ('payment_type', '=', 'inbound')
        ], limit=1)
        
        return method.id if method else False