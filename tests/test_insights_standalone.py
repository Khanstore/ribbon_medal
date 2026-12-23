import unittest,runpy
from pathlib import Path

lib=runpy.run_path(str(Path(__file__).resolve().parents[1]/'wizard/planning.py'))

class TestPlan(unittest.TestCase):
    def test_intent(self):
        for phrase,expected in [('কোন কোন অর্ডারের ডেলিভারি বাকি আছে','deliver'),('আজকে কতগুলো রিবন তৈরি করতে হবে','plan'),
              ('আগামী মাসে কোন কোন মেডেল','forecast'),('গত মাসে কত লাভ','margin'),('low stock','stock'),
              ('Customer history','history'),('Compare awards','awards'),('duplicate contacts','duplicate'),('Delete everything',None)]:
            self.assertEqual(lib['intent'](phrase),expected)
    def test_parts(self):
        tree={'product':8,'children':[{'product':4,'qty':2,'children':[{'product':1,'qty':3}]},{'product':2,'qty':0.12}]}
        self.assertEqual(list(lib['leaves'](tree,5)),[(1,30),(2,0.6)])
    def test_plan(self):
        self.assertEqual([lib['queue_day'](n,20) for n in (1,20,21,40,41)],[0,0,1,1,2])
    def test_forecast(self):
        self.assertEqual(lib['shortfall'](40,10,100,15),(50,20))
        self.assertEqual(lib['shortfall'](-1,0,0,30),(0,1))
        self.assertEqual(lib['shortfall'](300,10,100,30),(100,0))
