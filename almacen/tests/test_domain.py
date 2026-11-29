"""Fixtures aisladas: estos lotes nunca se insertan en el almacén real."""
import json
import sys
import tempfile
import unittest
import uuid
from decimal import Decimal as D
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from domain import Store, ValidationError, decimal

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'test.sqlite3'
        self.s=Store(self.path,observations=False)
    def tearDown(self): self.tmp.cleanup()
    def call(self,action,data,key=None): return self.s.dispatch(action,data,key or uuid.uuid4().hex)
    def lot(self,name,qty,price,expiry='2070-12-01',date='2026-01-01',ingredient='jamon',current=None,**kw):
        self.call('purchase',{'id':name,'date':date,'supplier':'Fixture','lines':[{'ingredient':ingredient,'packages':'1','unit_price':price}]})
        lid=name+'-L01-E01'
        self.call('lot/complete',dict(id=lid,initial_qty=qty,current_qty=qty if current is None else current,expires_at=expiry,reason='Medición de prueba',**kw))
        return lid
    def pair(self):
        return (self.lot('A','100','2.00'),self.lot('B','200','6.00',date='2026-02-01',expiry='2070-01-01'))
    def measure(self,qty,action='confirm',target='P001-01',ingredient='jamon',**kw):
        return self.call('measurements/'+action,{'target_type':'bread','target_id':target,'reason':'Corrección medida' if action=='correct' else '', 'items':[dict(ingredient_id=ingredient,role='relleno',qty=qty,**kw)]})
    def balance(self,lid):
        with self.s.session() as c:return self.s.balance(c,lid)
    def report(self):return self.s.state()['reports']['P001']
    def test_original_import_idempotent(self):
        x=self.s.state();self.assertEqual(len(x['lines']),12);self.assertEqual(len(x['lots']),19)
        self.assertEqual(x['total_assigned_cents'],3672);self.assertEqual(x['movements'],[])
        self.assertEqual(len(x['breads']),8);self.assertEqual(x['known_inventory_value'],'0.00')
        self.assertTrue(all(l['available'] is None for l in x['lots']))
        self.assertFalse(any(i.get('ingredient')=='serrano' for r in x['recipes'] if r['id']=='personal-v1' for i in json.loads(r['items_json'])))
        Store(self.path,observations=False)
        self.assertEqual(len(self.s.state()['lines']),12)
    def test_new_user_facts(self):
        s=Store(self.path);x=s.state();r=x['reports']['P001']
        self.assertEqual(x['productions'][0]['actual_made'],8)
        self.assertEqual(sum(v['qty'] for v in x['sales']),5)
        self.assertTrue(all(v['unit_price_cents'] is None for v in x['sales']))
        self.assertEqual(r['total'],'6.70');self.assertTrue(r['provisional'])
        self.assertEqual(len(r['measurements']),8)
        self.assertTrue(all(m['qty'] is None and m['aux_count']=='2.5' for m in r['measurements']))
        self.assertEqual(next(d['actual'] for d in r['differences'] if d['ingredient']=='queso'),'20.0')
        self.assertEqual(x['movements'],[])
        Store(self.path);self.assertEqual(len(s.state()['sales']),2)
    def test_fifo_multilot_cost(self):
        a,b=self.pair();self.measure('150')
        self.assertEqual(self.balance(a),(D(0),D(0)))
        self.assertEqual(self.balance(b),(D(150),D('4.50')))
        self.assertEqual(self.report()['ingredient_cost'],'3.50')
        self.assertEqual(self.s.state()['reconciliation']['difference'],'0.00')
    def test_fefo_uses_real_lot_cost(self):
        a,b=self.pair();self.measure('150',strategy='fefo')
        self.assertEqual(self.balance(a),(D(100),D(2)))
        self.assertEqual(self.balance(b),(D(50),D('1.50')))
        self.assertEqual(self.report()['ingredient_cost'],'4.50')
        self.assertTrue(self.report()['fifo_deviations'])
    def test_insufficient_transaction_rolls_back(self):
        a,b=self.pair();before=self.s.state()
        with self.assertRaises(ValidationError):self.measure('301')
        after=self.s.state();self.assertEqual(before['movements'],after['movements'])
        self.assertEqual(self.report()['measurements'],[])
    def test_unknown_lots_and_missing_not_zero(self):
        with self.assertRaises(ValidationError):self.measure('1')
        with self.assertRaises(ValidationError):self.measure(None)
        self.measure(None,'draft');self.assertEqual(self.report()['measurements'][0]['status'],'draft')
        self.measure('0');self.assertEqual(self.report()['measurements'][0]['qty'],'0')
        self.assertEqual(self.s.state()['movements'],[])
    def test_idempotency(self):
        self.pair();data={'target_type':'bread','target_id':'P001-01','items':[{'ingredient_id':'jamon','role':'relleno','qty':'150'}]}
        r=self.call('measurements/confirm',data,'same');count=len(self.s.state()['movements'])
        self.assertEqual(self.call('measurements/confirm',data,'same'),r)
        self.assertEqual(len(self.s.state()['movements']),count)
        with self.assertRaises(ValidationError):self.call('measurements/confirm',dict(data,reason='changed'),'same')
    def test_correction_preserves_history(self):
        a,b=self.pair();self.measure('150');self.measure('50','correct')
        self.assertEqual(self.balance(a),(D(50),D(1)))
        self.assertEqual(self.balance(b),(D(200),D(6)))
        self.assertEqual(self.report()['ingredient_cost'],'1.00')
        self.assertEqual(sum(m['kind']=='reversion' for m in self.s.state()['movements']),2)
        with self.assertRaises(ValidationError):self.measure('40')
    def test_merma_and_household_separated(self):
        a=self.lot('A','100','2')
        self.call('inventory/move',{'lot_id':a,'kind':'merma','qty':'20','reason':'Pérdida','production_id':'P001'})
        self.call('inventory/move',{'lot_id':a,'kind':'uso_domestico','qty':'10','reason':'Casa'})
        self.assertEqual(self.balance(a),(D(70),D('1.40')))
        self.assertEqual(self.report()['waste_cost'],'0.40')
        self.assertEqual(self.report()['total'],'0.40')
    def test_expired_not_used(self):
        a=self.lot('A','100','2',expiry='2000-01-01')
        with self.assertRaises(ValidationError):self.measure('1')
        self.call('inventory/move',{'lot_id':a,'kind':'merma','qty':'100','reason':'Caducado'})
        self.assertEqual(self.balance(a),(D(0),D(0)))
    def test_equivalence_requires_measured_lot(self):
        lid=self.lot('A','100','2',ingredient='queso',aux_count='10')
        self.measure(None,ingredient='queso',aux_count='2.5',lot_id=lid)
        self.assertEqual(self.report()['measurements'][0]['qty'],'25.000000')
        self.assertEqual(self.balance(lid),(D(75),D('1.50')))
    def test_package_pool_no_double_deduction(self):
        lid=self.lot('A','100','2',current='0',difference_kind='produccion_documentada',production_id='P001')
        self.assertEqual(self.report()['total'],'2.00')
        self.measure('50',lot_id=lid)
        self.assertEqual(self.balance(lid),(D(0),D(0)))
        self.assertEqual(self.report()['total'],'2.00')
        self.assertEqual(self.report()['documentary_ingredient_cost'],'1.00')
        self.measure('60','correct',lot_id=lid)
        self.assertEqual(self.report()['documentary_ingredient_cost'],'0.80')
        self.assertEqual(self.balance(lid),(D(0),D(0)))
        with self.assertRaises(ValidationError):self.measure('101','correct',lot_id=lid)
        self.assertEqual(self.report()['documentary_ingredient_cost'],'0.80')
        with self.assertRaises(ValidationError):self.call('movement/reverse',{'id':next(m['id'] for m in self.s.state()['movements'] if m['kind']=='consumo_envase'),'reason':'No permitido con atribución'})
    def test_documentary_claim_not_double_cost(self):
        self.s=Store(self.path)
        for n in (1,2):self.call('lot/complete',{'id':'C001-L02-E0'+str(n),'initial_qty':'100','current_qty':'0','difference_kind':'produccion_documentada','production_id':'P001','reason':'Envases agotados, peso verificado'})
        self.assertEqual(self.report()['total'],'6.70')
        self.measure('200')
        self.assertEqual(self.report()['total'],'6.70')
        self.assertEqual(self.report()['documentary_ingredient_cost'],'0.00')
    def test_other_ham_purchase_does_not_absorb_original_claim(self):
        self.s=Store(self.path)
        self.lot('NEW','100','2')
        self.measure('100')
        self.assertEqual(self.report()['total'],'8.70')

    def test_partial_close_reopen(self):
        with self.assertRaises(ValidationError):self.call('production/close',{'id':'P001','reason':'Cierre'})
        self.assertEqual(self.call('production/close',{'id':'P001','partial':True,'reason':'Pendiente de pesar'})['state'],'partial')
        with self.assertRaises(ValidationError):self.measure('0')
        self.call('production/close',{'id':'P001','action':'reopen','reason':'Continuar'})
        self.measure('0')
    def test_persistence_csv_json(self):
        a,b=self.pair();self.measure('150');s=Store(self.path,observations=False)
        self.assertEqual(s.state()['reports']['P001']['total'],'3.50')
        self.assertIn('consumo',s.csv_export().decode('utf-8-sig') if isinstance(s.csv_export(),bytes) else s.csv_export())
        json.dumps(s.state());self.assertEqual(s.state()['reconciliation']['remaining'],'4.50')
    def test_slices_and_decimal_validation(self):
        for x in ('NaN','Infinity','-1','1e100',1.2,True):
            with self.assertRaises(ValidationError):decimal(x)
        self.assertEqual(decimal('2,5'),D('2.5'))
    def test_sales_not_over_made(self):
        self.s=Store(self.path)
        with self.assertRaises(ValidationError):self.call('sale',{'batch_id':'R001','qty':'2','date':'2026-11-28'})
        self.assertEqual(sum(x['qty'] for x in self.s.state()['sales']),5)
    def test_shared_dough_not_double_counted(self):
        self.lot('F','100','2',ingredient='harina')
        self.call('measurements/confirm',{'target_type':'batch','target_id':'R001','items':[{'ingredient_id':'harina','role':'masa','qty':'100'}]})
        self.call('weights',{'target_type':'batch','id':'R001','dough_total':'100','dough_leftover':'10','dough_loss':'10'})
        for i in range(1,5):self.call('weights',{'target_type':'bread','id':'P001-0'+str(i),'dough_qty':'20'})
        r=self.report();self.assertEqual(r['ingredient_cost'],'1.60');self.assertEqual(r['waste_cost'],'0.20');self.assertEqual(r['total'],'1.80');self.assertEqual(r['leftover_dough_value'],'0.20')
        self.assertEqual(self.balance('F-L01-E01'),(D(0),D(0)))

    def test_complete_closure_and_actual_planning(self):
        for batch in ('R001','R002'):
            self.call('production/made',{'id':batch,'actual_made':'4','reason':'Fixture'})
            items=[{'ingredient_id':i,'role':'masa','qty':'0'} for i in ('leche','mantequilla','azucar','levadura','harina','sal')]+[{'ingredient_id':i,'role':'pintado','qty':'0'} for i in ('huevos','leche')]
            self.call('measurements/confirm',{'target_type':'batch','target_id':batch,'items':items})
            self.call('weights',{'target_type':'batch','id':batch,'dough_total':'100','dough_leftover':'0','dough_loss':'0'})
        for n in range(1,9):
            bid='P001-'+str(n).zfill(2)
            self.call('weights',{'target_type':'bread','id':bid,'dough_qty':'25','outcome':'apt'})
            self.call('measurements/confirm',{'target_type':'bread','target_id':bid,'items':[{'ingredient_id':i,'role':'relleno','qty':'0'} for i in ('jamon','queso','beicon','aceitunas','alcaparras','pasas')]})
        for e in self.report()['external_rows']:self.call('external',{'id':e['id'],'status':'not_applicable'})
        self.assertTrue(self.report()['complete'])
        self.assertEqual(self.call('production/close',{'id':'P001','reason':'Fixture completa'})['state'],'closed')
        with self.s.session() as c:
            plan=self.s.plan(c,{'breads':'8','recipe_id':'personal-v1','basis':'actual'})
            self.assertEqual(plan['sources'],['P001'])
            self.assertEqual(next(r['required'] for r in plan['rows'] if r['ingredient_id']=='jamon'),'0')
    def test_planning_formats_safety_and_unknowns(self):
        self.lot('F','100','2',ingredient='harina')
        self.call('ingredient/minimum',{'id':'harina','min_stock':'50'})
        self.call('offer',{'ingredient_id':'harina','supplier':'Alternativa','pack_qty':'500','price':'1','date':'2026-11-28'})
        with self.s.session() as c:plan=self.s.plan(c,{'breads':'8','recipe_id':'personal-v1','include_safety':True})
        flour=next(r for r in plan['rows'] if r['ingredient_id']=='harina')
        self.assertEqual(flour['required'],'1000');self.assertEqual(flour['deficit'],'950')
        self.assertEqual(flour['packages'],2);self.assertEqual(flour['estimated_cost'],'2.00')
        cheese=next(r for r in plan['rows'] if r['ingredient_id']=='queso')
        self.assertIsNone(cheese['packages']);self.assertTrue(cheese['pending'])
    def test_sale_price_audited_without_duplicate_sale(self):
        self.s=Store(self.path);sale=self.s.state()['sales'][0]
        self.call('sale/price',{'id':sale['id'],'unit_price':'10','reason':'Precio confirmado de prueba'})
        x=self.s.state();self.assertEqual(len(x['sales']),2)
        self.assertEqual(next(v['unit_price_cents'] for v in x['sales'] if v['id']==sale['id']),1000)
        self.assertEqual(x['movements'],[])

if __name__=='__main__':unittest.main()
