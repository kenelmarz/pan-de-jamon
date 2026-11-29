"""Almacén local. Todas las cantidades monetarias usan Decimal o céntimos enteros."""
import csv
import hashlib
import io
import json
import math
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

D = Decimal
ZERO = D('0')
CENT = D('0.01')
FILLINGS = ('jamon','queso','beicon','aceitunas','alcaparras','pasas')
DOUGH = ('leche','mantequilla','azucar','levadura','harina','sal')
EXTERNAL = ('electricidad','transporte','mano_obra','embalaje','otros')

class ValidationError(Exception):
    pass

def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')

def ident(prefix=''):
    return prefix + uuid.uuid4().hex

def decimal(value, required=True, positive=False):
    if value is None or value == '':
        if required:
            raise ValidationError('Falta una cantidad necesaria. Cero confirmado es distinto de pendiente.')
        return None
    if isinstance(value, (float, bool)):
        raise ValidationError('Envía las cantidades como texto decimal, no como coma flotante.')
    try:
        n = D(str(value).strip().replace(',', '.'))
    except InvalidOperation:
        raise ValidationError('Introduce un número decimal válido.')
    if not n.is_finite() or n < 0 or (positive and n <= 0) or n > D('1000000000') or n.as_tuple().exponent < -8:
        raise ValidationError('Cantidad fuera de rango. Usa hasta ocho decimales y valores no negativos.')
    return n

def ds(n):
    return None if n is None else format(n, 'f')

def money(n):
    return ds(n.quantize(CENT, rounding=ROUND_HALF_UP))

def cents(value):
    return int((decimal(value) * 100).quantize(D('1'), rounding=ROUND_HALF_UP))

def jd(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def valid_date(value, required=False):
    if not value:
        if required:
            raise ValidationError('La fecha es obligatoria.')
        return None
    try:
        date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValidationError('Fecha no válida. Usa AAAA-MM-DD.')
    return value

class Store:
    def __init__(self, path, observations=True):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.session() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript((Path(__file__).parent/'migrations/001.sql').read_text())
            c.execute('INSERT OR IGNORE INTO schema_version VALUES(1,?)', (now(),))
        with self.tx() as c:
            self.seed(c)
        self.migrate_facts(observations)
        with self.session() as c:
            c.executescript((Path(__file__).parent/'migrations/003.sql').read_text())
            c.execute('INSERT OR IGNORE INTO schema_version VALUES(3,?)',(now(),))

    def connect(self):
        c = sqlite3.connect(str(self.path), timeout=20)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=20000')
        return c

    @contextmanager
    def session(self):
        c = self.connect()
        try:
            with c:
                yield c
        finally:
            c.close()

    @contextmanager
    def tx(self):
        c = self.connect()
        try:
            c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def get(self, c, table, row_id):
        allowed = {'lots','ingredients','purchases','purchase_lines','productions','batches','breads','measurements','recipes','external_costs','movements'}
        if table not in allowed:
            raise ValidationError('Entidad no válida.')
        row = c.execute('SELECT * FROM '+table+' WHERE id=?', (row_id,)).fetchone()
        if row is None:
            raise ValidationError('No se encuentra el registro solicitado.')
        return dict(row)

    def audit(self, c, entity, entity_id, action, before, after, reason):
        c.execute('INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)', (ident('A'), now(), entity, entity_id, action, jd(before), jd(after), reason))

    def seed(self, c):
        if c.execute("SELECT 1 FROM settings WHERE key='seed_20261126'").fetchone():
            return
        ingredients = [
            ('huevos','Huevos grandes L','ud',None,1),('jamon','Jamón cocido P2','g','lonchas',1),
            ('queso','Queso gouda en lonchas','g','lonchas',1),('beicon','Beicon en lonchas','g','lonchas',1),
            ('azucar','Azúcar blanco','g',None,0),('aceitunas','Aceitunas sin hueso','g',None,1),
            ('leche','Leche entera','g',None,1),('alcaparras','Alcaparras','g',None,1),
            ('harina','Harina de fuerza','g',None,0),('mantequilla','Mantequilla','g',None,1),
            ('pasas','Pasas sultanas','g',None,0),('levadura','Levadura fresca','g',None,1),('sal','Sal','g',None,0)]
        c.executemany('INSERT OR IGNORE INTO ingredients(id,name,unit,aux_unit,perishable) VALUES(?,?,?,?,?)', ingredients)
        personal = [dict(ingredient=k,role='masa',qty=v,unit=u,per='batch') for k,v,u in [
            ('leche','250','g'),('mantequilla','100','g'),('azucar','50','g'),('levadura','25','g'),('harina','500','g'),('sal','1','cucharadita')]]
        personal += [dict(ingredient='huevos',role='pintado',qty='1',unit='ud',per='batch'),dict(ingredient='leche',role='pintado',qty=None,unit='g',per='batch')]
        personal += [dict(ingredient=k,role='relleno',qty=v,unit=u,per='bread') for k,v,u in [('queso','3','lonchas'),('jamon','4','lonchas'),('beicon','6','lonchas'),('aceitunas','37.5','g'),('alcaparras','11.25','g'),('pasas','18.75','g')]]
        c.execute('INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?,?,?,?)', ('personal-v1',1,'2026-11-26','Personal sin jamón serrano',4,'provisional',jd(personal),'Pauta explícita: 3 lonchas de queso por pan. Resto del relleno provisional, sin consumos confirmados. Mantequilla incluye pincelado interior. Documentos originales conservados sin cambios.'))
        # The legacy documents are an immutable source, not an active shopping recipe.
        c.execute('INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?,?,?,?)', ('documentos-originales',1,'2026-11-22','Documentos originales del chat',4,'archived','[]','Fuente: Word 01, 02 y 03. Contienen referencias históricas a jamón serrano; no se importan como receta personal ni como stock.'))
        self.new_purchase(c, dict(id='C001',date='2026-11-26',time='11:46',supplier='Mercadona · El Ortigal · San Cristóbal de La Laguna',ticket='3855-016-998634',ticket_total='32.37',notes='Pesos, lonchas y existencias pendientes. P2 es texto del ticket, no una equivalencia.',lines=[
            dict(ingredient=k,packages=n,unit_price=v,description=desc) for k,n,v,desc in [('huevos',1,'3.40','Caja de 12 huevos L'),('jamon',2,'3.35','Jamón cocido P2'),('queso',2,'1.75','Queso gouda en lonchas'),('beicon',4,'2.10','Beicon en lonchas'),('azucar',1,'1.15','Azúcar blanco'),('aceitunas',2,'2.00','Aceitunas sin hueso'),('leche',1,'2.07','Leche entera'),('alcaparras',1,'1.35','Alcaparras'),('harina',2,'0.90','Harina de fuerza')]]), seed=True)
        self.new_purchase(c, dict(id='C002',date='2026-11-26',time='11:44',supplier='Mercadona · El Ortigal · San Cristóbal de La Laguna',ticket='3855-016-998633',ticket_total='113.62',notes='Solo 4,35 € asignados. Excluidos jamón extrafino y demás artículos familiares.',lines=[dict(ingredient=k,packages=1,unit_price=v,description=k) for k,v in [('mantequilla','2.20'),('pasas','1.65'),('levadura','0.50')]]), seed=True)
        egg = c.execute("SELECT id FROM lots WHERE ingredient_id='huevos'").fetchone()
        c.execute("UPDATE lots SET initial_qty='12',aux_count='12' WHERE id=?",(egg['id'],))
        self.new_production(c,dict(id='P001',date='2026-11-26',recipe_id='personal-v1',batches=2,notes='Fecha del archivo de requisitos: 26/11/2026. Ocho panes previstos, todavía sin mediciones. Puede corregirse la fecha con motivo.'))
        c.execute("INSERT INTO settings VALUES('seed_20261126','1')")
        self.audit(c,'seed','20261126','import',None,{'assigned_cents':3672,'lines':12},'Importación única del archivo de requisitos; ninguna existencia se presume intacta.')

    def new_purchase(self, c, data, seed=False):
        pid = data.get('id') or ident('C')
        valid_date(data.get('date'), True)
        supplier = str(data.get('supplier','')).strip()
        if not supplier or not data.get('lines'):
            raise ValidationError('Indica proveedor y al menos un ingrediente.')
        prepared=[]
        for i,line in enumerate(data['lines']):
            ing=self.get(c,'ingredients',line['ingredient'])
            if not ing['active']:
                raise ValidationError('Ingrediente inactivo.')
            n=decimal(line.get('packages'), positive=True)
            if n!=n.to_integral_value() or n>1000:
                raise ValidationError('El número de envases debe ser entero entre 1 y 1000.')
            price=cents(line['unit_price'])
            prepared.append((line,int(n),price))
        assigned=sum(n*p for _,n,p in prepared)
        total=cents(data['ticket_total']) if data.get('ticket_total') not in (None,'') else None
        if total is not None and assigned>total:
            raise ValidationError('El importe asignado supera el total del ticket.')
        c.execute('INSERT INTO purchases(id,date,supplier,ticket,ticket_total_cents,assigned_cents,notes) VALUES(?,?,?,?,?,?,?)',(pid,data['date'],supplier,data.get('ticket'),total,assigned,data.get('notes','')))
        received=data['date']+('T'+data['time']+':00' if data.get('time') else '')
        for i,(line,n,price) in enumerate(prepared):
            lid=pid+'-L'+str(i+1).zfill(2)
            c.execute('INSERT INTO purchase_lines(id,purchase_id,ingredient_id,packages,unit_price_cents,amount_cents,description) VALUES(?,?,?,?,?,?,?)',(lid,pid,line['ingredient'],n,price,n*price,line.get('description','')))
            for j in range(n):
                c.execute('INSERT INTO lots(id,line_id,ingredient_id,received_at,cost_cents) VALUES(?,?,?,?,?)',(lid+'-E'+str(j+1).zfill(2),lid,line['ingredient'],received,price))
        self.audit(c,'purchase',pid,'create',None,data,'Compra documentada; envases pendientes de medir y confirmar.')
        return {'id':pid,'assigned_cents':assigned}

    def new_production(self,c,data):
        recipe=self.get(c,'recipes',data.get('recipe_id','personal-v1'))
        if recipe['state']=='archived':
            raise ValidationError('Elige una receta activa.')
        n=decimal(data.get('batches'),positive=True)
        if n!=n.to_integral_value() or n>50:
            raise ValidationError('Indica entre 1 y 50 remesas completas.')
        pid=data.get('id') or ident('P')
        valid_date(data.get('date'),True)
        count=int(n)*recipe['yield_breads']
        c.execute('INSERT INTO productions(id,date,recipe_id,planned_breads,notes) VALUES(?,?,?,?,?)',(pid,data['date'],recipe['id'],count,data.get('notes','')))
        for i in range(int(n)):
            bid=('R'+str(i+1).zfill(3)) if pid=='P001' else pid+'-R'+str(i+1).zfill(2)
            c.execute('INSERT INTO batches(id,production_id) VALUES(?,?)',(bid,pid))
            for j in range(recipe['yield_breads']):
                bread=pid+'-'+str(i*recipe['yield_breads']+j+1).zfill(2)
                c.execute('INSERT INTO breads(id,batch_id) VALUES(?,?)',(bread,bid))
        for cat in EXTERNAL:
            c.execute('INSERT INTO external_costs(id,production_id,category) VALUES(?,?,?)',(pid+'-'+cat,pid,cat))
        self.audit(c,'production',pid,'create',None,data,'Previsión sin movimientos de almacén.')
        return {'id':pid}

    def balance(self,c,lot_id):
        rows=c.execute('SELECT qty,value FROM movements WHERE lot_id=?',(lot_id,))
        q=v=ZERO
        for r in rows:
            q+=D(r['qty']);v+=D(r['value'])
        return q,v

    def movement(self,c,lot,kind,qty,value,reason,production=None,target=None,measurement=None,reversal=None):
        mid=ident('M')
        c.execute('INSERT INTO movements(id,at,ingredient_id,lot_id,kind,qty,value,production_id,target_id,measurement_id,reason,reversal_of) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(mid,now(),lot['ingredient_id'],lot['id'],kind,ds(qty),ds(value),production,target,measurement,reason,reversal))
        return mid

    def complete_lot(self,c,data):
        lot=self.get(c,'lots',data['id'])
        if lot['confirmed']:
            raise ValidationError('Envase ya confirmado. Corrige el saldo con un ajuste auditable; no cambies la entrada original.')
        ing=self.get(c,'ingredients',lot['ingredient_id'])
        qty=decimal(data.get('initial_qty'),positive=True)
        current=decimal(data.get('current_qty'))
        if current>qty:
            raise ValidationError('El saldo inicial observado no puede superar el contenido inicial. Registra una entrada adicional o un ajuste documentado.')
        reason=str(data.get('reason','')).strip()
        if not reason:
            raise ValidationError('Indica cómo has confirmado las existencias y el motivo de las diferencias.')
        net=decimal(data.get('net_qty'),False)
        drained=decimal(data.get('drained_qty'),False)
        if ing['id'] in ('aceitunas','alcaparras') and (drained is None or drained!=qty):
            raise ValidationError('Para este ingrediente la cantidad utilizable debe coincidir con los gramos escurridos medidos.')
        if net is not None and ing['unit']=='g' and qty>net:
            raise ValidationError('El peso utilizable no puede superar el peso neto.')
        if drained is not None and net is not None and drained>net:
            raise ValidationError('El peso escurrido no puede superar el peso neto.')
        aux=decimal(data.get('aux_count'),False,positive=True)
        expiry=valid_date(data.get('expires_at'))
        opened=valid_date(data.get('opened_at'))
        tare=decimal(data.get('tare'),False)
        c.execute('UPDATE lots SET initial_qty=?,net_qty=?,drained_qty=?,tare=?,aux_count=?,manufacturer_lot=?,expires_at=?,expiry_kind=?,opened_at=?,confirmed=1,notes=? WHERE id=?',(ds(qty),ds(net),ds(drained),ds(tare),ds(aux),data.get('manufacturer_lot'),expiry,data.get('expiry_kind'),opened,data.get('notes',''),lot['id']))
        lot=self.get(c,'lots',lot['id'])
        self.movement(c,lot,'entrada',qty,D(lot['cost_cents'])/100,reason)
        if current<qty:
            kind=data.get('difference_kind','ajuste')
            if kind not in ('uso_domestico','merma','ajuste','produccion_documentada'):
                raise ValidationError('Clasifica la diferencia como uso doméstico, merma o ajuste.')
            production=None
            if kind=='produccion_documentada':
                production=data.get('production_id')
                self.assert_open(c,production)
                kind='consumo_envase'
            self.take(c,ing['id'],qty-current,kind,reason,lot_id=lot['id'],production=production,allow_expired=True)
        self.audit(c,'lot',lot['id'],'complete',None,data,reason)
        return {'id':lot['id']}

    def lot_metadata(self,c,data):
        old=self.get(c,'lots',data['id'])
        reason=str(data.get('reason','')).strip()
        if not reason: raise ValidationError('Indica el motivo de la corrección.')
        valid_date(data.get('expires_at'));valid_date(data.get('opened_at'))
        c.execute('UPDATE lots SET manufacturer_lot=?,expires_at=?,expiry_kind=?,opened_at=?,notes=? WHERE id=?',(data.get('manufacturer_lot'),data.get('expires_at') or None,data.get('expiry_kind'),data.get('opened_at') or None,data.get('notes',''),old['id']))
        self.audit(c,'lot',old['id'],'metadata',old,self.get(c,'lots',old['id']),reason)
        return {'id':old['id']}

    def eligible(self,c,ingredient,allow_expired=False):
        result=[]
        for r in c.execute('SELECT * FROM lots WHERE ingredient_id=? AND confirmed=1 ORDER BY received_at,id',(ingredient,)):
            r=dict(r);r['available'],r['value']=self.balance(c,r['id'])
            r['expired']=bool(r['expires_at'] and r['expires_at']<date.today().isoformat())
            if r['available']>0 and (allow_expired or not r['expired']):result.append(r)
        return result

    def take(self,c,ingredient,qty,kind,reason,lot_id=None,production=None,target=None,measurement=None,allow_expired=False,strategy='fifo'):
        if qty==0:return []
        # A retrospectively confirmed empty package already left physical stock.
        # Allocate measurements against that recorded consumption before taking stock again.
        allocation_ids=[]
        if measurement and production:
            pools=self.pool_balance(c,production,ingredient)
            if lot_id:pools=[r for r in pools if r['lot_id']==lot_id]
            if strategy=='fefo':pools.sort(key=lambda r:(r.get('expires_at') or '9999-12-31',r['received_at'],r['lot_id'],r['id']))
            for pool in pools:
                part=min(qty,pool['unassigned_qty'])
                if part<=0:continue
                value=pool['unassigned_value'] if part==pool['unassigned_qty'] else (part*(-D(pool['value']))/(-D(pool['qty']))).quantize(D('0.000000000001'),rounding=ROUND_HALF_UP)
                aid=ident('AL')
                c.execute('INSERT INTO measurement_allocations VALUES(?,?,?,?,?,?,?,?)',(aid,now(),measurement,pool['id'],ds(part),ds(value),'Atribución de consumo de envase ya registrado; no es otra salida',None))
                allocation_ids.append(aid);qty-=part
                if qty==0:return allocation_ids
        lots=self.eligible(c,ingredient,allow_expired)
        if strategy not in ('fifo','fefo'):
            raise ValidationError('Método de selección no válido.')
        if lot_id:
            lots=[r for r in lots if r['id']==lot_id]
        elif strategy=='fefo':
            lots.sort(key=lambda r:(r['expires_at'] or '9999-12-31',r['received_at'],r['id']))
        if sum((r['available'] for r in lots),ZERO)<qty:
            raise ValidationError('Stock utilizable insuficiente. Completa los envases, confirma existencias o registra una entrada/ajuste. No se admiten saldos negativos.')
        pending=qty;ids=list(allocation_ids)
        for lot in lots:
            part=min(pending,lot['available'])
            # Assign the last fraction of a lot its remaining exact ledger value.
            value=lot['value'] if part==lot['available'] else (part*(D(lot['cost_cents'])/100)/D(lot['initial_qty'])).quantize(D('0.000000000001'),rounding=ROUND_HALF_UP)
            if value>lot['value']:
                raise ValidationError('No se puede valorar esta salida: revisa los ajustes de valor del lote.')
            ids.append(self.movement(c,lot,kind,-part,-value,reason,production,target,measurement))
            pending-=part
            if pending==0:break
        return ids

    def inventory_move(self,c,data):
        lot=self.get(c,'lots',data['lot_id'])
        if not lot['confirmed']:
            raise ValidationError('Completa y confirma primero el envase.')
        qty=decimal(data.get('qty'),positive=True)
        reason=str(data.get('reason','')).strip()
        if not reason:raise ValidationError('El motivo es obligatorio.')
        kind=data.get('kind')
        if kind in ('merma','uso_domestico','ajuste_salida'):
            production=data.get('production_id') or None
            target=data.get('target_id') or None
            if production:self.get(c,'productions',production)
            if target:
                b=self.get(c,'breads',target);batch=self.get(c,'batches',b['batch_id'])
                if production!=batch['production_id']:raise ValidationError('El pan no pertenece a esa producción.')
            if production and kind!='merma':raise ValidationError('Solo las mermas de producción pueden imputarse aquí a una producción.')
            if production:self.assert_open(c,production)
            ids=self.take(c,lot['ingredient_id'],qty,kind,reason,lot_id=lot['id'],production=production,target=target,allow_expired=True)
        elif kind=='ajuste_entrada':
            value=decimal(data.get('value'))
            expected=qty*(D(lot['cost_cents'])/100)/D(lot['initial_qty'])
            if abs(value-expected)>D('0.005'):raise ValidationError('Un ajuste de este lote debe conservar su coste unitario. Para una nueva compra con otro precio registra otro lote.')
            ids=[self.movement(c,lot,kind,qty,expected,reason)]
        else:raise ValidationError('Tipo de movimiento no permitido.')
        self.audit(c,'lot',lot['id'],kind,None,data,reason)
        return {'movements':ids}

    def reverse(self,c,move_id,reason):
        m=self.get(c,'movements',move_id)
        if m['kind']=='entrada' or m['reversal_of']:
            raise ValidationError('No se puede revertir una entrada original ni una reversión desde esta acción.')
        if c.execute('SELECT 1 FROM movements WHERE reversal_of=?',(move_id,)).fetchone():
            raise ValidationError('Este movimiento ya está revertido.')
        if m['production_id']:self.assert_open(c,m['production_id'])
        if m['measurement_id']:
            raise ValidationError('Corrige la medición completa desde Producción para conservar su coherencia.')
        if m['kind']=='consumo_envase' and sum((D(r[0]) for r in c.execute('SELECT qty FROM measurement_allocations WHERE movement_id=?',(m['id'],))),ZERO)>0:raise ValidationError('Corrige primero las mediciones atribuidas a este envase antes de revertirlo.')
        lot=self.get(c,'lots',m['lot_id'])
        q,v=self.balance(c,lot['id'])
        if q-D(m['qty'])<0 or v-D(m['value'])<0:
            raise ValidationError('La reversión dejaría saldo negativo. Revisa primero los movimientos posteriores.')
        mid=self.movement(c,lot,'reversion',-D(m['qty']),-D(m['value']),reason,m['production_id'],m['target_id'],reversal=move_id)
        self.audit(c,'movement',move_id,'reverse',m,{'reversal_id':mid},reason)
        return {'id':mid}

    def assert_open(self,c,pid):
        p=self.get(c,'productions',pid)
        if p['state']!='open':raise ValidationError('Producción cerrada. Reábrela con un motivo antes de modificar registros.')

    def target(self,c,typ,target):
        if typ=='bread':
            b=self.get(c,'breads',target);batch=self.get(c,'batches',b['batch_id']);return batch['production_id']
        if typ=='batch':return self.get(c,'batches',target)['production_id']
        raise ValidationError('Destino de medición no válido.')

    def measurements(self,c,data,action='draft'):
        typ=data['target_type'];target=data['target_id'];pid=self.target(c,typ,target)
        self.assert_open(c,pid)
        reason=str(data.get('reason','')).strip()
        if action=='correct' and not reason:raise ValidationError('La corrección necesita un motivo.')
        seen=set();ids=[]
        for item in data.get('items',[]):
            ingredient=item['ingredient_id'];role=item['role']
            allowed=(typ=='bread' and role=='relleno' and ingredient in FILLINGS) or (typ=='batch' and ((role=='masa' and ingredient in DOUGH) or (role=='pintado' and ingredient in ('huevos','leche'))))
            if not allowed:raise ValidationError('Ingrediente o uso no válido para esta medición.')
            if (ingredient,role) in seen:raise ValidationError('Ingrediente duplicado en el formulario.')
            seen.add((ingredient,role))
            qty=decimal(item.get('qty'),False);aux=decimal(item.get('aux_count'),False)
            ing=self.get(c,'ingredients',ingredient)
            if aux is not None and not ing['aux_unit']:raise ValidationError('Este ingrediente no se mide en lonchas.')
            row=c.execute('SELECT * FROM measurements WHERE target_type=? AND target_id=? AND role=? AND ingredient_id=?',(typ,target,role,ingredient)).fetchone()
            old=dict(row) if row else None
            expected=item.get('revision')
            if old and expected is not None and int(expected)!=old['revision']:
                raise ValidationError('Otro dispositivo ha cambiado esta medición. Recarga antes de guardar.')
            if old and old['status']=='confirmed' and action!='correct':
                raise ValidationError('Medición confirmada: usa Corregir, indica un motivo y conserva la trazabilidad.')
            if action=='correct' and (not old or old['status']!='confirmed'):
                raise ValidationError('Solo se corrigen mediciones confirmadas.')
            if old and old['status']=='confirmed':
                allocations=c.execute('SELECT a.* FROM measurement_allocations a WHERE measurement_id=? AND reversal_of IS NULL AND NOT EXISTS(SELECT 1 FROM measurement_allocations r WHERE r.reversal_of=a.id)',(old['id'],)).fetchall()
                for a in allocations:
                    c.execute('INSERT INTO measurement_allocations VALUES(?,?,?,?,?,?,?,?)',(ident('AL'),now(),old['id'],a['movement_id'],ds(-D(a['qty'])),ds(-D(a['value'])),reason,a['id']))
                moves=c.execute('SELECT m.* FROM movements m WHERE measurement_id=? AND kind!=? AND reversal_of IS NULL AND NOT EXISTS(SELECT 1 FROM movements r WHERE r.reversal_of=m.id)',(old['id'],'reversion')).fetchall()
                for move in moves:
                    lot=self.get(c,'lots',move['lot_id'])
                    self.movement(c,lot,'reversion',-D(move['qty']),-D(move['value']),reason,pid,target,old['id'],move['id'])
            lotid=item.get('lot_id') or None
            if lotid:
                l=self.get(c,'lots',lotid)
                if l['ingredient_id']!=ingredient:raise ValidationError('El lote pertenece a otro ingrediente.')
            if action!='draft' and qty is None:
                if aux is not None and lotid:
                    lot=self.get(c,'lots',lotid)
                    if not lot['confirmed'] or not lot['aux_count'] or D(lot['aux_count'])<=0:
                        raise ValidationError('Completa las lonchas y los gramos del lote antes de convertir.')
                    qty=(aux*D(lot['initial_qty'])/D(lot['aux_count'])).quantize(D('0.000001'))
                else:raise ValidationError('Introduce la cantidad real, o lonchas con un lote y una equivalencia medida. Si no se usa, confirma cero.')
            mid=old['id'] if old else ident('Q')
            status='draft' if action=='draft' else 'confirmed'
            revision=old['revision']+1 if old else 1
            vals=(pid,typ,target,role,ingredient,ds(qty),ds(aux),lotid,status,revision,now(),item.get('notes',''))
            if old:
                c.execute('UPDATE measurements SET production_id=?,target_type=?,target_id=?,role=?,ingredient_id=?,qty=?,aux_count=?,lot_id=?,status=?,revision=?,updated_at=?,notes=? WHERE id=?',vals+(mid,))
            else:c.execute('INSERT INTO measurements(id,production_id,target_type,target_id,role,ingredient_id,qty,aux_count,lot_id,status,revision,updated_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(mid,)+vals)
            if status=='confirmed':
                self.take(c,ingredient,qty,'consumo',reason or 'Medición real confirmada',lotid,pid,target,mid,strategy=item.get('strategy','fifo'))
            c.execute('UPDATE measurements SET aux_confirmed=? WHERE id=?',(1 if aux is not None and (action!='draft' or (old and old.get('aux_confirmed') and old['aux_count']==ds(aux))) else 0,mid))
            self.audit(c,'measurement',mid,action,old,self.get(c,'measurements',mid),reason or 'Registro de medición')
            ids.append(mid)
        if not ids:raise ValidationError('No hay mediciones para guardar.')
        return {'ids':ids,'status':status}

    def weights(self,c,data):
        typ=data['target_type'];pid=self.target(c,typ,data['id']);self.assert_open(c,pid)
        table='breads' if typ=='bread' else 'batches';old=self.get(c,table,data['id'])
        fields=('dough_qty','before_baking','after_baking','leftover') if typ=='bread' else ('dough_total','dough_leftover','dough_loss')
        vals={f:ds(decimal(data.get(f),False)) for f in fields}
        vals['notes']=data.get('notes','')
        if typ=='bread':
            outcome=data.get('outcome') or None
            if outcome not in (None,'apt','not_apt'):raise ValidationError('Estado del pan no válido.')
            vals['outcome']=outcome
        c.execute('UPDATE '+table+' SET '+','.join(f+'=?' for f in vals)+' WHERE id=?',tuple(vals.values())+(data['id'],))
        self.audit(c,typ,data['id'],'weights',old,self.get(c,table,data['id']),data.get('reason') or 'Pesos y estado de producción')
        return {'id':data['id']}

    def external(self,c,data):
        old=self.get(c,'external_costs',data['id']);self.assert_open(c,old['production_id'])
        qty=decimal(data.get('qty'),False);rate=decimal(data.get('rate'),False);direct=decimal(data.get('amount'),False)
        state=data.get('status','pending');prop=decimal(data.get('proportion'),False)
        if state not in ('pending','confirmed','not_applicable'):raise ValidationError('Estado de coste no válido.')
        if old['status']!='pending' and not str(data.get('reason','')).strip():raise ValidationError('Indica el motivo de corrección del coste externo.')
        if prop is not None and prop>100:raise ValidationError('La proporción imputable debe estar entre 0 y 100 %.')
        if direct is not None and (qty is not None or rate is not None):raise ValidationError('Usa importe directo O cantidad y tarifa, no ambos.')
        if state=='confirmed' and (prop is None or (direct is None and (qty is None or rate is None))):
            raise ValidationError('Falta importe o cantidad y tarifa, o proporción imputable.')
        c.execute('UPDATE external_costs SET qty=?,rate=?,amount=?,proportion=?,status=?,evidence=?,notes=? WHERE id=?',(ds(qty),ds(rate),ds(direct),ds(prop),state,data.get('evidence',''),data.get('notes',''),old['id']))
        self.audit(c,'external',old['id'],'update',old,self.get(c,'external_costs',old['id']),data.get('reason') or 'Coste externo registrado')
        return {'id':old['id']}

    def price_history(self,c):
        result=[]
        for r in c.execute('SELECT l.*,p.supplier,p.date,pl.description FROM lots l JOIN purchase_lines pl ON pl.id=l.line_id JOIN purchases p ON p.id=pl.purchase_id WHERE l.confirmed=1'):
            r=dict(r);r['unit_cost']=ds(D(r['cost_cents'])/100/D(r['initial_qty']));result.append(r)
        return result

    def report(self,c,pid):
        p=self.get(c,'productions',pid);recipe=self.get(c,'recipes',p['recipe_id'])
        batches=[dict(r) for r in c.execute('SELECT * FROM batches WHERE production_id=? ORDER BY id',(pid,))]
        breads=[dict(r) for r in c.execute('SELECT b.* FROM breads b JOIN batches r ON r.id=b.batch_id WHERE r.production_id=? ORDER BY b.id',(pid,))]
        measurements=[dict(r) for r in c.execute('SELECT * FROM measurements WHERE production_id=?',(pid,))]
        mm={(m['target_type'],m['target_id'],m['role'],m['ingredient_id']):m for m in measurements}
        moves=[dict(r) for r in c.execute('SELECT * FROM movements WHERE production_id=?',(pid,))]
        costs={}
        for m in moves:
            if m['measurement_id']:costs[m['measurement_id']]=costs.get(m['measurement_id'],ZERO)-D(m['value'])
        for a in c.execute('SELECT a.* FROM measurement_allocations a JOIN measurements m ON m.id=a.measurement_id WHERE m.production_id=?',(pid,)):
            costs[a['measurement_id']]=costs.get(a['measurement_id'],ZERO)+D(a['value'])
        missing=[];stats={};byingredient={};bcost={b['id']:ZERO for b in breads};bwaste={b['id']:ZERO for b in breads};batch_reports=[]
        for b in breads:
            if b.get('variant')=='infantil' and not any(m['target_type']=='bread' and m['target_id']==b['id'] and m['ingredient_id']=='aceitunas' and m['status']=='confirmed' for m in measurements):missing.append(b['id']+': confirmar ceros del pan infantil')
            if b['outcome'] is None:missing.append(b['id']+': aptitud pendiente')
            for ing in FILLINGS:
                m=mm.get(('bread',b['id'],'relleno',ing))
                if not m or m['status']!='confirmed':missing.append(b['id']+': '+ing+' pendiente')
                else:
                    cost=costs.get(m['id'],ZERO);bcost[b['id']]+=cost
                    byingredient[ing]=byingredient.get(ing,ZERO)+cost
                    stats.setdefault(ing,[]).append(D(m['qty']))
        leftover_value=dough_loss_value=ZERO
        methods={}
        for batch in batches:
            if batch.get('actual_made') is None:missing.append(batch['id']+': rendimiento real pendiente')
            bb=[b for b in breads if b['batch_id']==batch['id']]
            weighed=all(b['dough_qty'] is not None and D(b['dough_qty'])>0 for b in bb)
            portion=sum((D(b['dough_qty'] or '0') for b in bb),ZERO)
            shares={b['id']:(D(b['dough_qty'])/portion if weighed else D(1)/len(bb)) for b in bb}
            method='peso de masa' if weighed else 'partes iguales por falta de pesos completos'
            methods[batch['id']]=method
            doughcost=paintcost=ZERO
            for role,ings in [('masa',DOUGH),('pintado',('huevos','leche'))]:
                for ing in ings:
                    m=mm.get(('batch',batch['id'],role,ing))
                    if not m or m['status']!='confirmed':missing.append(batch['id']+': '+ing+' '+role+' pendiente')
                    else:
                        cost=costs.get(m['id'],ZERO)
                        if role=='masa':doughcost+=cost
                        else:paintcost+=cost
                        byingredient[ing]=byingredient.get(ing,ZERO)+cost
            total=decimal(batch['dough_total'],False);left=decimal(batch['dough_leftover'],False);loss=decimal(batch['dough_loss'],False)
            balanced=weighed and total is not None and total>0 and left is not None and loss is not None and abs(total-portion-left-loss)<=D('0.01')
            if not balanced:missing.append(batch['id']+': falta conciliar masa total, porciones, sobrante y pérdida')
            if balanced:
                lv=doughcost*left/total;dv=doughcost*loss/total
                leftover_value+=lv;dough_loss_value+=dv
                for b in bb:
                    bcost[b['id']]+=doughcost*D(b['dough_qty'])/total+paintcost*shares[b['id']]
                    bwaste[b['id']]+=dv*shares[b['id']]
            else:
                # Until the mass balance exists this allocation is explicitly provisional.
                for b in bb:bcost[b['id']]+=(doughcost+paintcost)*shares[b['id']]
            batch_reports.append(dict(id=batch['id'],method=method,dough_balanced=balanced,raw_dough_cost=money(doughcost),paint_cost=money(paintcost),leftover_value=money(doughcost*left/total) if balanced else None,dough_loss_cost=money(doughcost*loss/total) if balanced else None))
        external_total=ZERO;external_rows=[]
        for r in c.execute('SELECT * FROM external_costs WHERE production_id=?',(pid,)):
            r=dict(r);amount=None
            if r['status']=='not_applicable':amount=ZERO
            elif r['status']=='confirmed':
                base=D(r['amount']) if r['amount'] is not None else D(r['qty'])*D(r['rate'])
                amount=base*D(r['proportion'])/100;external_total+=amount
            else:missing.append('Coste externo '+r['category']+' pendiente')
            r['allocated_cost']=money(amount) if amount is not None else None;external_rows.append(r)
        real_waste=ZERO
        for m in moves:
            if m['measurement_id'] is None and (m['kind']=='merma' or (m['reversal_of'] and self.get(c,'movements',m['reversal_of'])['kind']=='merma')):
                real_waste-=D(m['value'])
        allweighed=all(b['dough_qty'] is not None and D(b['dough_qty'])>0 for b in breads)
        sumweights=sum((D(b['dough_qty'] or '0') for b in breads),ZERO)
        erows=[]
        total=ZERO
        # Reconcile rounding per bread, preserving the rounded global production cost.
        for b in breads:
            share=D(b['dough_qty'])/sumweights if allweighed else D(1)/len(breads)
            ingredient=bcost[b['id']];waste=bwaste[b['id']]+real_waste*share;ext=external_total*share
            cost=ingredient+waste+ext;total+=cost
            erows.append(dict(id=b['id'],batch_id=b['batch_id'],outcome=b['outcome'],ingredients=money(ingredient),waste=money(waste),external=money(ext),total=money(cost),allocation=methods[b['batch_id']]))
        pools=self.pool_balance(c,pid)
        pool_remaining={}
        for pool in pools:
            pool_remaining[pool['ingredient_id']]=pool_remaining.get(pool['ingredient_id'],ZERO)+pool['unassigned_value']
        documentary=sum(pool_remaining.values(),ZERO)
        if documentary>0:
            missing.append('Hay consumos de envases que todavía no están atribuidos a mediciones individuales o compartidas')
            for row in erows:
                row['total']=money(D(row['total'])+documentary/len(erows));row['documentary_ingredients']=money(documentary/len(erows))
        package_rows=[]
        for claim in c.execute('SELECT pu.*,pl.ingredient_id FROM package_uses pu JOIN purchase_lines pl ON pl.id=pu.line_id WHERE pu.production_id=?',(pid,)):
            claim=dict(claim); paid=D(claim['cost_cents'])/100
            booked=-sum((D(r[0]) for r in c.execute('SELECT m.value FROM movements m JOIN lots l ON l.id=m.lot_id WHERE m.production_id=? AND l.line_id=? AND m.measurement_id IS NOT NULL',(pid,claim['line_id']))),ZERO)
            booked+=sum((D(r[0]) for r in c.execute('SELECT a.value FROM measurement_allocations a JOIN movements m ON m.id=a.movement_id JOIN lots l ON l.id=m.lot_id JOIN measurements q ON q.id=a.measurement_id WHERE q.production_id=? AND l.line_id=?',(pid,claim['line_id']))),ZERO)
            booked+=sum((pool['unassigned_value'] for pool in pools if self.get(c,'lots',pool['lot_id'])['line_id']==claim['line_id']),ZERO)
            unallocated=max(ZERO,paid-booked)
            if unallocated>0:
                documentary+=unallocated
                missing.append('Consumo de envases completos de '+claim['ingredient_id']+': falta conciliar gramos y lotes; coste documentado sin distribución real por pan')
                for row in erows:
                    row['total']=money(D(row['total'])+unallocated/len(erows))
                    row['documentary_ingredients']=money(D(row.get('documentary_ingredients','0'))+unallocated/len(erows))
            if booked>paid+CENT:missing.append('El consumo por gramos de '+claim['ingredient_id']+' supera los envases declarados: revisar')
            package_rows.append(dict(claim,documented_cost=money(paid),booked_cost=money(booked),pending_allocation=money(unallocated)))
        total+=documentary
        rounded=D(money(total));rounding=rounded-sum((D(r['total']) for r in erows),ZERO)
        if erows:erows[-1]['total']=money(D(erows[-1]['total'])+rounding)
        for batch_report in batch_reports:
            rows=[r for r in erows if r['batch_id']==batch_report['id']]
            batch_report['total']=money(sum((D(r['total']) for r in rows),ZERO))
        apt=sum(b['outcome']=='apt' for b in breads)
        for ing,values in stats.items():stats[ing]=dict(count=len(values),mean=ds(sum(values,ZERO)/len(values)),min=ds(min(values)),max=ds(max(values)))
        ingredient_total=sum(bcost.values(),ZERO)
        differences=[]
        for item in json.loads(recipe['items_json']):
            matching=[m for m in measurements if m['role']==item['role'] and m['ingredient_id']==item['ingredient'] and (m['status']=='confirmed' or (item['unit']=='lonchas' and m.get('aux_confirmed')))]
            if item['unit']=='lonchas':actual=sum((D(m['aux_count']) for m in matching if m['aux_count'] is not None),ZERO);n=sum(m['aux_count'] is not None for m in matching)
            elif item['unit'] in ('g','ud'):actual=sum((D(m['qty']) for m in matching),ZERO);n=len(matching)
            else:actual=None;n=0
            expected=D(item['qty'])*(len(breads) if item['per']=='bread' else len(batches)) if item['qty'] is not None else None
            differences.append(dict(ingredient=item['ingredient'],role=item['role'],unit=item['unit'],expected=ds(expected),actual=ds(actual) if n else None,measured=n,required=len(breads) if item['per']=='bread' else len(batches),difference=ds(actual-expected) if actual is not None and expected is not None and n==(len(breads) if item['per']=='bread' else len(batches)) else None))
        if pid=='P001' and c.execute("SELECT 1 FROM observations WHERE production_id=? AND field='child_bread'",(pid,)).fetchone() and not any(b.get('variant')=='infantil' for b in breads):missing.append('Identificar el pan infantil antes de cerrar la producción completa')
        fifo_deviations=[]
        for m in moves:
            if m['kind']!='consumo' or c.execute('SELECT 1 FROM movements WHERE reversal_of=?',(m['id'],)).fetchone():continue
            chosen=self.get(c,'lots',m['lot_id'])
            for earlier in c.execute('SELECT * FROM lots WHERE ingredient_id=? AND confirmed=1 AND (received_at<? OR (received_at=? AND id<?))',(m['ingredient_id'],chosen['received_at'],chosen['received_at'],chosen['id'])):
                if earlier['expires_at'] and earlier['expires_at']<m['at'][:10]:continue
                qty_before=sum((D(r[0]) for r in c.execute('SELECT qty FROM movements WHERE lot_id=? AND at<?',(earlier['id'],m['at']))),ZERO)
                if qty_before>0:fifo_deviations.append(dict(movement=m['id'],actual_lot=chosen['id'],earlier_lot=earlier['id']));break
        return dict(production=p,batches=batch_reports,breads=erows,measurements=measurements,missing=missing,complete=not missing,provisional=bool(missing),ingredient_cost=money(ingredient_total+documentary),documentary_ingredient_cost=money(documentary),package_evidence=package_rows,waste_cost=money(real_waste+dough_loss_value),external_cost=money(external_total),total=money(total),apt_breads=apt,mean_per_apt=money(total/apt) if apt else None,leftover_dough_value=money(leftover_value),rounding_adjustment=money(rounding),stats=stats,ingredient_breakdown={k:money(v) for k,v in byingredient.items()},differences=differences,external_rows=external_rows,fifo_deviations=fifo_deviations,external_allocation='peso de masa' if allweighed else 'partes iguales')

    def close(self,c,data):
        report=self.report(c,data['id']);p=report['production']
        action=data.get('action','close');reason=str(data.get('reason','')).strip()
        if not reason:raise ValidationError('Indica un motivo o nota de cierre.')
        if action=='reopen':
            state='open'
        else:
            if p['state']!='open':raise ValidationError('La producción ya está cerrada.')
            if report['missing'] and not data.get('partial'):raise ValidationError('Faltan datos para el cierre completo. Completa las mediciones o elige Cierre parcial.')
            state='partial' if report['missing'] else 'closed'
        c.execute('UPDATE productions SET state=?,closure_json=? WHERE id=?',(state,jd(report) if state!='open' else None,p['id']))
        self.audit(c,'production',p['id'],action,p,{'state':state,'missing':report['missing']},reason)
        return {'state':state,'missing':report['missing']}

    def recipe_confirm(self,c,data):
        old=self.get(c,'recipes',data['id'])
        if old['state']=='archived':raise ValidationError('Conserva la receta histórica y confirma una variante personal.')
        reason=str(data.get('reason','')).strip()
        if not reason:raise ValidationError('Explica qué receta estás confirmando.')
        items=data.get('items',json.loads(old['items_json']))
        keys=set()
        for item in items:
            ing=self.get(c,'ingredients',item['ingredient'])
            key=(item['ingredient'],item['role'])
            if key in keys:raise ValidationError('Ingrediente y uso duplicados.')
            keys.add(key)
            decimal(item.get('qty'),False)
            if item.get('unit') not in ('g','ud','lonchas','cucharadita') or item.get('per') not in ('batch','bread'):
                raise ValidationError('Unidad o ámbito de receta no válido.')
            if item['unit']=='ud' and ing['unit']!='ud':raise ValidationError('La unidad no coincide con el ingrediente.')
        if keys!={(x['ingredient'],x['role']) for x in json.loads(old['items_json'])}:raise ValidationError('Conserva todos los ingredientes y usos; confirma cero si no se utilizan.')
        version=c.execute('SELECT max(version) FROM recipes WHERE name=?',(old['name'],)).fetchone()[0]+1
        rid=ident('REC')
        c.execute('INSERT INTO recipes VALUES(?,?,?,?,?,?,?,?)',(rid,version,date.today().isoformat(),old['name'],old['yield_breads'],'confirmed',jd(items),reason))
        self.audit(c,'recipe',rid,'version',old,self.get(c,'recipes',rid),reason)
        return {'id':rid,'version':version}

    def plan(self,c,data):
        count=decimal(data.get('breads'),positive=True)
        if count!=count.to_integral_value() or count>10000:raise ValidationError('Número de panes no válido.')
        recipe=self.get(c,'recipes',data.get('recipe_id','personal-v1'))
        if recipe['state']=='archived':raise ValidationError('Receta archivada no utilizable para compras.')
        nb=math.ceil(count/recipe['yield_breads'])
        needs={};pending={};basis=data.get('basis','recipe');sources=[]
        if basis=='actual':
            prods=c.execute("SELECT id FROM productions WHERE recipe_id=? AND state='closed'",(recipe['id'],)).fetchall()
            if not prods:raise ValidationError('No hay producciones completas cerradas de esta versión para calcular medias comparables.')
            accumulated={};total_breads=0
            for prod in prods:
                rep=self.report(c,prod['id'])
                if not rep['complete']:continue
                total_breads+=rep['production']['planned_breads'];sources.append(prod['id'])
                for m in rep['measurements']:
                    if m['status']=='confirmed':accumulated[m['ingredient_id']]=accumulated.get(m['ingredient_id'],ZERO)+D(m['qty'])
            if not total_breads:raise ValidationError('Las producciones comparables aún contienen datos pendientes.')
            needs={k:v/total_breads*count for k,v in accumulated.items()}
        elif basis=='recipe':
            for item in json.loads(recipe['items_json']):
                k=item['ingredient'];qty=decimal(item['qty'],False)
                if qty is None:
                    detail=('; intervalo '+str(item['qty_min'])+'–'+str(item['qty_max'])+' '+item['unit']) if item.get('qty_min') is not None else ''
                    pending.setdefault(k,[]).append('Cantidad de '+item['role']+' pendiente'+detail);continue
                qty*=count if item['per']=='bread' else nb
                unit=item['unit'];ing=self.get(c,'ingredients',k)
                if unit!=ing['unit']:
                    if unit=='lonchas':
                        history=[r for r in self.price_history(c) if r['ingredient_id']==k and r['aux_count'] and D(r['aux_count'])>0]
                        if history:
                            latest=sorted(history,key=lambda x:(x['received_at'],x['id']))[-1]
                            qty=qty*D(latest['initial_qty'])/D(latest['aux_count'])
                        else:pending.setdefault(k,[]).append('Falta equivalencia medida de lonchas a gramos');continue
                    else:pending.setdefault(k,[]).append('Falta cantidad en '+ing['unit']+'; no se convierte una cucharadita sin medición');continue
                needs[k]=needs.get(k,ZERO)+qty
        else:raise ValidationError('Base de planificación no válida.')
        rows=[]
        history=self.price_history(c)
        for ingrow in c.execute('SELECT * FROM ingredients WHERE active=1 ORDER BY name'):
            ing=dict(ingrow);k=ing['id'];need=needs.get(k);available=sum((r['available'] for r in self.eligible(c,k)),ZERO)
            safety=D(ing['min_stock']) if ing['min_stock'] is not None and data.get('include_safety') else ZERO
            unknown=c.execute('SELECT count(*) FROM lots WHERE ingredient_id=? AND confirmed=0',(k,)).fetchone()[0]
            offers=[]
            for h in history:
                if h['ingredient_id']==k:offers.append(dict(supplier=h['supplier'],description=h['description'],pack_qty=h['initial_qty'],price_cents=h['cost_cents'],date=h['date']))
            for o in c.execute('SELECT * FROM offers WHERE ingredient_id=?',(k,)):offers.append(dict(o))
            for o in offers:o['unit_cost']=ds(D(o['price_cents'])/100/D(o['pack_qty']))
            offers.sort(key=lambda o:(D(o['unit_cost']),o['date']))
            incomplete=k in pending or need is None
            deficit=max(ZERO,(need or ZERO)+safety-available) if not incomplete else None
            offer=offers[0] if offers else None
            packages=int((deficit/D(offer['pack_qty'])).to_integral_value(rounding='ROUND_CEILING')) if deficit is not None and offer else None
            rows.append(dict(ingredient_id=k,name=ing['name'],unit=ing['unit'],required=ds(need),available=ds(available),safety=ds(safety),deficit=ds(deficit),packages=packages,estimated_cost=money(D(packages*offer['price_cents'])/100) if packages is not None else None,surplus=ds(available+D(packages)*D(offer['pack_qty'])-(need or ZERO)) if packages is not None else None,offer=offer,offers=offers,pending=pending.get(k,[]),unconfirmed_lots=unknown))
        return dict(breads=int(count),batches=nb,recipe=recipe,basis=basis,sources=sources,provisional=recipe['state']!='confirmed' and basis=='recipe',rows=rows)

    def state(self):
        with self.session() as c:
            ingredients=[dict(r) for r in c.execute('SELECT * FROM ingredients ORDER BY name')]
            lots=[];alerts=[]
            for r in c.execute('SELECT l.*,i.name,i.unit,i.perishable,p.supplier,p.date AS purchase_date,pl.description FROM lots l JOIN ingredients i ON i.id=l.ingredient_id JOIN purchase_lines pl ON pl.id=l.line_id JOIN purchases p ON p.id=pl.purchase_id ORDER BY l.received_at,l.id'):
                r=dict(r);qty,value=self.balance(c,r['id']);r['available']=ds(qty) if r['confirmed'] else None;r['remaining_value']=ds(value) if r['confirmed'] else None
                r['unit_cost']=ds(D(r['cost_cents'])/100/D(r['initial_qty'])) if r['confirmed'] else None
                r['expired']=bool(r['expires_at'] and r['expires_at']<date.today().isoformat())
                if r['perishable'] and not r['expires_at'] and (not r['confirmed'] or qty>0):alerts.append(r['name']+' · '+r['id']+': fecha de caducidad pendiente')
                if r['expired'] and qty>0:alerts.append(r['name']+' · '+r['id']+': caducado; registrar retirada')
                lots.append(r)
            for ing in ingredients:
                ls=[r for r in lots if r['ingredient_id']==ing['id']]
                ing['available']=ds(sum((D(r['available']) for r in ls if r['confirmed'] and not r['expired']),ZERO)) if any(r['confirmed'] for r in ls) else None
                ing['value']=ds(sum((D(r['remaining_value']) for r in ls if r['confirmed']),ZERO)) if any(r['confirmed'] for r in ls) else None
                ing['pending_lots']=sum(not r['confirmed'] for r in ls)
                eligible=self.eligible(c,ing['id'])
                ing['fifo_lot']=eligible[0]['id'] if eligible else None
                fefo=sorted(eligible,key=lambda x:(x['expires_at'] or '9999-12-31',x['received_at'],x['id']))
                ing['fefo_lot']=fefo[0]['id'] if fefo else None
            purchases=[dict(r) for r in c.execute('SELECT * FROM purchases ORDER BY date,id')]
            lines=[dict(r) for r in c.execute('SELECT * FROM purchase_lines ORDER BY id')]
            productions=[dict(r) for r in c.execute('SELECT * FROM productions ORDER BY date,id')]
            recipes=[dict(r) for r in c.execute('SELECT * FROM recipes ORDER BY name,version')]
            reports={p['id']:self.report(c,p['id']) for p in productions}
            known=sum((D(r['remaining_value']) for r in lots if r['confirmed']),ZERO)
            pending=sum(r['cost_cents'] for r in lots if not r['confirmed'])
            return dict(today=date.today().isoformat(),ingredients=ingredients,lots=lots,purchases=purchases,lines=lines,recipes=recipes,productions=productions,batches=[dict(r) for r in c.execute('SELECT * FROM batches ORDER BY id')],breads=[dict(r) for r in c.execute('SELECT * FROM breads ORDER BY id')],reports=reports,alerts=alerts,known_inventory_value=money(known),pending_purchase_cents=pending,total_assigned_cents=sum(p['assigned_cents'] for p in purchases),movements=[dict(r) for r in c.execute('SELECT * FROM movements ORDER BY at DESC,id DESC')],audit=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY at DESC LIMIT 300')],observations=[dict(r) for r in c.execute('SELECT * FROM observations ORDER BY at,id')],sales=[dict(r) for r in c.execute('SELECT * FROM sales ORDER BY date,id')],measurement_allocations=[dict(r) for r in c.execute('SELECT * FROM measurement_allocations ORDER BY at,id')],package_uses=[dict(r) for r in c.execute('SELECT * FROM package_uses')],offers=[dict(r) for r in c.execute('SELECT * FROM offers')],history=self.price_history(c),reconciliation=self.reconcile(c))

    def reconcile(self,c):
        totals={};acquisition=ZERO;remaining=ZERO
        for r in c.execute('SELECT * FROM movements'):
            v=D(r['value']);totals[r['kind']]=totals.get(r['kind'],ZERO)+v
            remaining+=v
            if r['kind']=='entrada':acquisition+=v
        return dict(acquisition=money(acquisition),remaining=money(remaining),movements={k:money(v) for k,v in totals.items()},difference=money(acquisition+sum((v for k,v in totals.items() if k!='entrada'),ZERO)-remaining))

    def dispatch(self,action,data,key):
        if not key or len(key)>200:raise ValidationError('Falta la clave de operación. Recarga el formulario e inténtalo de nuevo.')
        digest=hashlib.sha256(jd({'action':action,'data':data}).encode()).hexdigest()
        with self.tx() as c:
            old=c.execute('SELECT * FROM requests WHERE key=?',(key,)).fetchone()
            if old:
                if old['hash']!=digest:raise ValidationError('La clave de operación ya se usó con otros datos.')
                return json.loads(old['response_json'])
            if action=='lot/complete':result=self.complete_lot(c,data)
            elif action=='lot/metadata':result=self.lot_metadata(c,data)
            elif action=='inventory/move':result=self.inventory_move(c,data)
            elif action=='movement/reverse':
                reason=str(data.get('reason','')).strip()
                if not reason:raise ValidationError('Indica el motivo de la reversión.')
                result=self.reverse(c,data['id'],reason)
            elif action=='measurements/draft':result=self.measurements(c,data,'draft')
            elif action=='measurements/confirm':result=self.measurements(c,data,'confirm')
            elif action=='measurements/correct':result=self.measurements(c,data,'correct')
            elif action=='sale':result=self.sale(c,data)
            elif action=='sale/reverse':result=self.sale_reverse(c,data)
            elif action=='sale/price':result=self.sale_price(c,data)
            elif action=='production/made':result=self.mark_made(c,data)
            elif action=='bread/child':result=self.child_bread(c,data)
            elif action=='weights':result=self.weights(c,data)
            elif action=='external':result=self.external(c,data)
            elif action=='purchase':result=self.new_purchase(c,data)
            elif action=='production':result=self.new_production(c,data)
            elif action=='production/close':result=self.close(c,data)
            elif action=='production/date':
                p=self.get(c,'productions',data['id']);self.assert_open(c,p['id']);valid_date(data['date'],True)
                if not str(data.get('reason','')).strip():raise ValidationError('Indica el motivo de cambio de fecha.')
                c.execute('UPDATE productions SET date=? WHERE id=?',(data['date'],p['id']));self.audit(c,'production',p['id'],'date',p,data,data['reason']);result={'id':p['id']}
            elif action=='recipe/version':result=self.recipe_confirm(c,data)
            elif action=='ingredient/minimum':
                ing=self.get(c,'ingredients',data['id']);v=decimal(data.get('min_stock'),False)
                c.execute('UPDATE ingredients SET min_stock=? WHERE id=?',(ds(v),ing['id']));self.audit(c,'ingredient',ing['id'],'minimum',ing,data,'Stock de seguridad configurado');result={'id':ing['id']}
            elif action=='offer':
                self.get(c,'ingredients',data['ingredient_id']);q=decimal(data['pack_qty'],positive=True);price=cents(data['price']);valid_date(data['date'],True)
                if not str(data.get('supplier','')).strip():raise ValidationError('Indica el proveedor.')
                oid=ident('O');c.execute('INSERT INTO offers VALUES(?,?,?,?,?,?,?,?)',(oid,data['ingredient_id'],data['supplier'],data.get('description',''),ds(q),price,data['date'],data.get('notes','')));self.audit(c,'offer',oid,'create',None,data,'Referencia manual de compra');result={'id':oid}
            else:raise ValidationError('Acción no reconocida.')
            c.execute('INSERT INTO requests VALUES(?,?,?,?)',(key,digest,jd(result),now()))
            return result

    def csv_export(self):
        data=self.state();buf=io.StringIO();w=csv.writer(buf,delimiter=';')
        fields=['id','at','ingredient_id','lot_id','kind','qty','value','production_id','target_id','measurement_id','reason','reversal_of']
        w.writerow(fields)
        for r in data['movements']:
            # Prevent spreadsheet formula execution in user-entered descriptions.
            w.writerow([("'"+str(r[k])) if isinstance(r[k],str) and r[k].startswith(('=','+','@','\t','\r')) else r[k] for k in fields])
        return '\ufeff'+buf.getvalue()

    def migrate_facts(self,apply=True):
        with self.session() as c:
            c.executescript((Path(__file__).parent/'migrations/002.sql').read_text())
        with self.tx() as c:
            if not c.execute('SELECT 1 FROM schema_version WHERE version=2').fetchone():
                for table,column,declaration in [('productions','actual_made','INTEGER'),('productions','operational_state',"TEXT NOT NULL DEFAULT 'planned'"),('batches','actual_made','INTEGER'),('breads','variant','TEXT'),('measurements','aux_confirmed','INTEGER NOT NULL DEFAULT 0')]:
                    columns=[r['name'] for r in c.execute('PRAGMA table_info('+table+')')]
                    if column not in columns:c.execute('ALTER TABLE '+table+' ADD COLUMN '+column+' '+declaration)
                c.execute('INSERT INTO schema_version VALUES(2,?)',(now(),))
            if not apply or c.execute("SELECT 1 FROM settings WHERE key='observations_20261128'").fetchone():return
            p=self.get(c,'productions','P001');old=self.get(c,'recipes','personal-v1');items=json.loads(old['items_json'])
            for item in items:
                if item['role']=='relleno' and item['ingredient']=='queso':item['qty']='2.5';item['certainty']='pauta confirmada por la usuaria'
                if item['role']=='relleno' and item['ingredient']=='beicon':item['qty']=None;item['qty_min']='5';item['qty_max']='6';item['certainty']='intervalo observado; falta dato individual'
            c.execute('INSERT INTO recipes VALUES(?,?,?,?,?,?,?,?)',('personal-v2',2,'2026-11-28',old['name'],4,'provisional',jd(items),'Actualización solicitada: queso 2,5 lonchas por pan; beicon entre 5 y 6 según el pan. Resto de cantidades sin pesos reales. Sin jamón serrano. Versión anterior conservada.'))
            c.execute("UPDATE productions SET date='2026-11-28',recipe_id='personal-v2',actual_made=8,operational_state='made' WHERE id='P001'")
            c.execute("UPDATE batches SET actual_made=4 WHERE production_id='P001'")
            self.audit(c,'production','P001','observed_completion',p,self.get(c,'productions','P001'),'La usuaria confirma el 28/11/2026 dos remesas terminadas, ocho panes; se conserva en auditoría la fecha prevista del archivo 26/11/2026. El cierre contable sigue pendiente.')
            source='Mensaje de la usuaria del 28/11/2026 y foto original de la carpeta'
            facts=[('queso','slices_per_bread',{'value':'2.5','total_slices':'20'},'confirmed'),('beicon','slices_range',{'min':'5','max':'6','breads':8},'range'),('jamon','whole_packages_used',{'packages':2,'purchase':'C001','amount':'6.70'},'confirmed'),('aceitunas','leftover',{'description':'Sobra de los dos botes; cantidad pendiente de pesar'},'qualitative'),('pasas','leftover',{'description':'Sobra muchísimo; cantidad pendiente de pesar'},'qualitative'),('alcaparras','leftover',{'description':'Sobra muchísimo; cantidad pendiente de pesar'},'qualitative'),(None,'child_bread',{'count':1,'ingredients':['beicon','queso','jamon'],'bread_id':None},'confirmed_unassigned'),(None,'photo',{'filename':'0A2A6727-85A5-495B-A219-AEA4E0F95D27_4_5005_c.jpeg','description':'Referencia visual del relleno, no una medición de pesos o sobrantes'},'visual')]
            for i,(ing,field,value,certainty) in enumerate(facts):
                c.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)',('OBS-20261128-'+str(i+1),'P001',None,ing,field,jd(value),certainty,source,now()))
            c.execute('INSERT INTO package_uses VALUES(?,?,?,?,?,?)',('ENV-JAMON-P001','P001','C001-L02',2,670,'Dos paquetes completos para ocho panes, confirmado por la usuaria. Sin asumir gramos ni reparto individual.'))
            for bread in c.execute("SELECT b.* FROM breads b JOIN batches r ON r.id=b.batch_id WHERE r.production_id='P001'").fetchall():
                mid='Q-QUESO-'+bread['id']
                c.execute('INSERT OR IGNORE INTO measurements(id,production_id,target_type,target_id,role,ingredient_id,aux_count,status,updated_at,notes,aux_confirmed) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(mid,'P001','bread',bread['id'],'relleno','queso','2.5','draft',now(),'Pauta de lonchas confirmada por la usuaria para esta elaboración; gramos y lotes pendientes.',1))
            for bid,qty in [('R001',3),('R002',2)]:
                c.execute('INSERT INTO sales(id,batch_id,qty,date,notes) VALUES(?,?,?,?,?)',('VENTA-'+bid+'-20261128',bid,qty,'2026-11-28','Cantidad vendida confirmada por la usuaria. Precio de venta y panes individuales sin identificar.'))
            c.execute("INSERT INTO settings VALUES('observations_20261128','1')")
            self.audit(c,'observations','P001','import',None,{'made':8,'sold':5,'unassigned_child':1},source)

    def sale(self,c,data):
        batch=self.get(c,'batches',data['batch_id'])
        qty=decimal(data.get('qty'),positive=True)
        if qty!=qty.to_integral_value():raise ValidationError('La venta se registra en panes completos.')
        if batch['actual_made'] is None:raise ValidationError('Confirma primero cuántos panes se han elaborado en la remesa.')
        sold=sum(r[0] for r in c.execute("SELECT qty FROM sales WHERE batch_id=? AND state='confirmed'",(batch['id'],)))
        if sold+int(qty)>batch['actual_made']:raise ValidationError('La venta supera los panes elaborados que quedan sin vender.')
        price=cents(data['unit_price']) if data.get('unit_price') not in (None,'') else None
        valid_date(data.get('date'),True);sid=ident('V')
        c.execute('INSERT INTO sales(id,batch_id,qty,unit_price_cents,date,notes) VALUES(?,?,?,?,?,?)',(sid,batch['id'],int(qty),price,data['date'],data.get('notes','')))
        self.audit(c,'sale',sid,'create',None,data,'Venta registrada; no vuelve a descontar ingredientes.')
        return {'id':sid}

    def sale_price(self,c,data):
        row=c.execute('SELECT * FROM sales WHERE id=?',(data['id'],)).fetchone()
        reason=str(data.get('reason','')).strip()
        if not row or row['state']!='confirmed' or not reason:raise ValidationError('La venta debe estar activa e indicar el motivo del precio o corrección.')
        price=cents(data['unit_price'])
        c.execute('UPDATE sales SET unit_price_cents=? WHERE id=?',(price,row['id']))
        self.audit(c,'sale',row['id'],'price',dict(row),{'unit_price_cents':price},reason)
        return {'id':row['id']}

    def sale_reverse(self,c,data):
        row=c.execute('SELECT * FROM sales WHERE id=?',(data['id'],)).fetchone()
        reason=str(data.get('reason','')).strip()
        if not row or row['state']!='confirmed' or not reason:raise ValidationError('La venta debe estar activa y la anulación necesita un motivo.')
        c.execute("UPDATE sales SET state='reversed' WHERE id=?",(data['id'],))
        self.audit(c,'sale',data['id'],'reverse',dict(row),{'state':'reversed'},reason)
        return {'id':data['id']}

    def mark_made(self,c,data):
        batch=self.get(c,'batches',data['id']);self.assert_open(c,batch['production_id'])
        qty=decimal(data['actual_made'])
        if qty!=qty.to_integral_value() or qty>1000:raise ValidationError('Indica un número entero de panes elaborados.')
        planned=c.execute('SELECT count(*) FROM breads WHERE batch_id=?',(batch['id'],)).fetchone()[0]
        if qty>planned:raise ValidationError('Crea primero los panes previstos correspondientes.')
        sold=sum(r[0] for r in c.execute("SELECT qty FROM sales WHERE batch_id=? AND state='confirmed'",(batch['id'],)))
        if qty<sold:raise ValidationError('No puede haber menos panes elaborados que vendidos.')
        c.execute('UPDATE batches SET actual_made=? WHERE id=?',(int(qty),batch['id']))
        total=c.execute('SELECT sum(actual_made) FROM batches WHERE production_id=?',(batch['production_id'],)).fetchone()[0]
        c.execute("UPDATE productions SET actual_made=?,operational_state='made' WHERE id=?",(total,batch['production_id']))
        self.audit(c,'batch',batch['id'],'made',batch,data,data.get('reason') or 'Rendimiento real confirmado')
        return {'id':batch['id']}

    def child_bread(self,c,data):
        bread=self.get(c,'breads',data['id']);batch=self.get(c,'batches',bread['batch_id']);self.assert_open(c,batch['production_id'])
        if batch['production_id']!='P001':raise ValidationError('La observación pendiente pertenece a P001.')
        old=c.execute("SELECT b.id FROM breads b JOIN batches r ON r.id=b.batch_id WHERE r.production_id='P001' AND b.variant='infantil'").fetchone()
        if old and old['id']!=bread['id']:raise ValidationError('Ya hay un pan infantil identificado. Corrige primero la identificación anterior con un ajuste documentado.')
        for ing in ('aceitunas','alcaparras','pasas'):
            m=c.execute("SELECT * FROM measurements WHERE target_type='bread' AND target_id=? AND ingredient_id=? AND role='relleno'",(bread['id'],ing)).fetchone()
            if m and m['status']=='confirmed' and D(m['qty'])>0:raise ValidationError('Este pan tiene consumos confirmados de '+ing+'. Corrígelos antes de marcarlo como infantil.')
        items=[]
        for ing in ('aceitunas','alcaparras','pasas'):
            m=c.execute("SELECT * FROM measurements WHERE target_type='bread' AND target_id=? AND ingredient_id=? AND role='relleno'",(bread['id'],ing)).fetchone()
            if not m or m['status']!='confirmed':items.append(dict(ingredient_id=ing,role='relleno',qty='0'))
        if items:self.measurements(c,dict(target_type='bread',target_id=bread['id'],items=items,reason='Pan infantil identificado por la usuaria; solo queso, beicon y jamón'),'confirm')
        c.execute("UPDATE breads SET variant='infantil' WHERE id=?",(bread['id'],))
        self.audit(c,'bread',bread['id'],'child_variant',bread,data,'Identificación explícita del pan sin aceitunas, alcaparras ni pasas.')
        return {'id':bread['id']}

    def pool_balance(self,c,production,ingredient=None):
        query="SELECT m.*,l.received_at,l.expires_at FROM movements m JOIN lots l ON l.id=m.lot_id WHERE m.production_id=? AND m.kind='consumo_envase' AND NOT EXISTS(SELECT 1 FROM movements r WHERE r.reversal_of=m.id)"
        args=[production]
        if ingredient:query+=' AND m.ingredient_id=?';args.append(ingredient)
        query+=' ORDER BY l.received_at,l.id,m.at,m.id'
        pools=[]
        for row in c.execute(query,args):
            row=dict(row);aq=av=ZERO
            for a in c.execute('SELECT qty,value FROM measurement_allocations WHERE movement_id=?',(row['id'],)):
                aq+=D(a['qty']);av+=D(a['value'])
            row['unassigned_qty']=-D(row['qty'])-aq;row['unassigned_value']=-D(row['value'])-av
            if row['unassigned_qty']>0:pools.append(row)
        return pools
