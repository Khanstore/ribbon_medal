import ast
import csv
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class RankSetup(unittest.TestCase):
    def test_existing_ranks_reused(self):
        source = ROOT / 'models/rm_ranks.py'
        fn = next(n for n in ast.walk(ast.parse(source.read_text()))
                  if isinstance(n, ast.FunctionDef) and n.name == 'rm_load_access_ranks')
        fn.decorator_list = []
        scope = dict(Path=Path, csv=csv, __file__=str(source))
        exec(ast.unparse(fn), scope)
        with (ROOT / 'data/rm.forces.csv').open() as f:
            forces = {'ribbon_medal.' + r['id']: Obj(id=i) for i, r in enumerate(csv.DictReader(f), 1)}
        records = [Obj(force_id=forces['ribbon_medal.force_police'], code='ti', name='Local TI')]
        model = Obj(env=Obj(su=True, ref=forces.__getitem__), search=lambda domain: records)
        model.with_context = lambda **kw: model

        def create(values):
            for row in values:
                records.append(Obj(force_id=Obj(id=row['force_id']), code=row['code'], name=row['name']))

        model.create = create
        for _ in range(2):
            scope['rm_load_access_ranks'](model)
            self.assertEqual(len(records), 72)
            self.assertEqual(records[0].name, 'Local TI')

    def test_seniority(self):
        tree = ET.parse(ROOT / 'data/rm_ranks_data.xml')
        levels = {row.get('id'): int(row.findtext("field[@name='seniority_level']"))
                  for row in tree.iter('record')}
        self.assertEqual([levels['Police_ranks_' + key] for key in
                          ('IGP', 'Add_IGP', 'DIG', 'Add_DIG', 'sr_sp', 'SP')], [16, 15, 14, 13, 12, 11])
