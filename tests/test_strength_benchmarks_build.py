import unittest
from scripts.build_strength_benchmarks import build, eligible, percentile

class BenchmarkBuildTests(unittest.TestCase):
 def row(self, **changes):
  return dict(Name='Lifter',Sex='M',Event='SBD',Equipment='Raw',Tested='Yes',Age='25',BodyweightKg='65',TotalKg='400',Place='1',Best3SquatKg='150',Best3BenchKg='100',Best3DeadliftKg='150',**changes)
 def test_filters(self):
  row=self.row()
  self.assertIsNotNone(eligible(row))
  for key,value in [('Event','B'),('Equipment','Wraps'),('Tested','No'),('Sex',''),('Age',''),('Age','17'),('Age','NaN'),('BodyweightKg','200'),('TotalKg','0'),('Place','DQ'),('Best3BenchKg','-100')]:
   self.assertIsNone(eligible({**row,key:value}),(key,value))
 def test_percentile_and_deduplication(self):
  self.assertEqual(percentile([10,20,30,40,50],20),18)
  row=self.row();rows=[{**row,'Name':f'Lifter{i}','Best3BenchKg':str(50+i)} for i in range(100)]
  cells,n=build(rows+rows)
  bench=next(c for c in cells if c['lift']=='bench')
  self.assertEqual(n,200);self.assertEqual(bench['n'],100)
  self.assertEqual(bench['thresholds_kg'][2],99.5)
 def test_sparse_and_tied_cells_excluded(self):
  row=self.row()
  self.assertEqual(build([{**row,'Name':str(i)} for i in range(99)])[0],[])
  self.assertEqual(build([{**row,'Name':str(i)} for i in range(100)])[0],[])
 def test_best_per_lifter_within_group(self):
  row=self.row();rows=[{**row,'Name':str(i),'Best3BenchKg':str(50+i)} for i in range(100)]
  cells,_=build(rows+[{**r,'Best3BenchKg':str(float(r['Best3BenchKg'])+10)} for r in rows])
  self.assertEqual(next(c for c in cells if c['lift']=='bench')['thresholds_kg'][2],109.5)
if __name__=='__main__':unittest.main()
