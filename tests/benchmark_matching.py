"""Standalone synthetic CSV and contact candidate test. No production records or SQL."""
import ast,csv,re,unicodedata
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace
from io import StringIO
from time import perf_counter

base=Path(__file__).resolve().parents[1]
def extract(path,names):
    for node in ast.walk(ast.parse((base/path).read_bytes())):
        if isinstance(node,ast.FunctionDef) and node.name in names:
            node.decorator_list=[]
            exec(compile(ast.Module(body=[node],type_ignores=[]),path,'exec'),globals())
extract('tools/bulk_order.py',['_identifier','_mobile_key'])
extract('models/rm_bulk_order.py',['_personnel_match_index'])
extract('models/rm_bulk_order_line.py',['_compute_match_candidates'])
extract('wizard/rm_bulk_order_import.py',['_read_csv'])

class Rows(list):
    def grouped(self,key):
        return {self[0].bulk_id:self}
class Contacts:
    count=0
    def with_company(self,*args):return self
    def with_context(self,**kw):return self
    def search_fetch(self,domain,cols):
        self.count+=1
        bp,phones=set(domain[-2][2]),set(domain[-1][2])
        return [r for r in self.people if r.rm_bulk_bp_key in bp or r.rm_bulk_mobile_key in phones]
    def browse(self,ids):return ids
    def search(self,domain):return []
class Bulk:
    company_id=SimpleNamespace(id=1)
    _personnel_match_index=_personnel_match_index

if __name__=='__main__':
    people=Contacts()
    people.people=[SimpleNamespace(id=i,rm_bulk_bp_key=str(8100000000+i),rm_bulk_mobile_key='+88017%08d'%i) for i in range(1,20001)]
    batch=Bulk()
    batch.env={'res.partner':people,'rm.ranks':people}
    raw=''.join('%d,%d,017%08d\n'%(i,8100000000+i,i) for i in range(1,2001)).encode()
    start=perf_counter()
    rows=Rows(SimpleNamespace(bulk_id=batch,corrected_bp='',corrected_mobile='',source_bp=b,source_mobile=m) for i,b,m in _read_csv(None,raw))
    _compute_match_candidates(rows)
    elapsed=perf_counter()-start
    assert len(rows)==2000 and people.count==1
    assert all(r.bp_match_ids==r.mobile_match_ids==[i] for i,r in enumerate(rows,1))
    print('CSV and contact matching, 2000/20000, 1 simulated search_fetch, %.3f seconds'%elapsed)
