from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

class SupplierPayment(models.Model):
    _name = 'supplier.payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Supplier Payment (Décaissement)'
    _rec_name = 'reference'
    _order = 'date desc, id desc'

    @api.model
    def create(self, vals):
        if vals.get('reference', _('New')) == _('New'):
            vals['reference'] = self.env['ir.sequence'].next_by_code('supplier.payment') or _('New')
        return super(SupplierPayment, self).create(vals)

    reference = fields.Char(string='Référence', default=_('New'), readonly=True, tracking=True)
    name = fields.Char(string='Description', tracking=True)
    partner_id = fields.Many2one('res.partner', string='Fournisseur', required=True, tracking=True)
    amount = fields.Float(string='Montant', required=True, tracking=True)
    date = fields.Date(string='Date', default=fields.Date.today, required=True, tracking=True)
    
    payment_method = fields.Selection([
        ('cash', 'Espèces'),
        ('check', 'Chèque'),
        ('bank', 'Virement Bancaire'),
    ], string='Mode de paiement', required=True, tracking=True, default='bank')
    
    check_number = fields.Char(string='Numéro de Chèque')
    bank_reference = fields.Char(string='Référence Bancaire')
    invoice_id = fields.Many2one('account.move', string='Facture Fournisseur', 
                                  domain=[('move_type', '=', 'in_invoice')])
    
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('paid', 'Payé'),
        ('cancel', 'Annulé'),
    ], string='État', default='draft', tracking=True)
    
    user_id = fields.Many2one('res.users', string='Créé par', default=lambda self: self.env.user)
    
    @api.constrains('amount')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Le montant doit être supérieur à 0"))
    
    def action_confirm(self):
        for rec in self:
            rec.state = 'confirmed'
            rec.message_post(body=f"✅ Décaissement confirmé pour un montant de {rec.amount} €")
    
    def action_paid(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError(_("Seul un décaissement confirmé peut être marqué comme payé"))
            rec.state = 'paid'
            rec.message_post(body=f"💸 Décaissement effectué - Montant: {rec.amount} €")
           # self.env['finance.cash.flow'].refresh_flow()
    
    def action_cancel(self):
        for rec in self:
            if rec.state == 'paid':
                raise UserError(_("Impossible d'annuler un paiement déjà effectué"))
            rec.state = 'cancel'
            rec.message_post(body=f"❌ Décaissement annulé")