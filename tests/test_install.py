import importlib.util, pathlib, tempfile, unittest
P=pathlib.Path(__file__).resolve().parents[1]/'tools'/'skillhub.py'
s=importlib.util.spec_from_file_location('skillhub',P); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class InstallTest(unittest.TestCase):
 def test_install_update_and_local_change(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t); name='sample'; src=root/'skills'/name; src.mkdir(parents=True)
   f=src/'SKILL.md'; f.write_text('---\nname: sample\ndescription: Sample test\n---\nFirst\n',encoding='utf-8')
   dest=root/'project'/'.agents'/'skills'; c={'skills':{name:{'status':'approved','version':'1','sha256':m.digest(src)}}}
   m.deploy(m.install_plan(root,c,[name],dest),dest)
   self.assertEqual(m.install_plan(root,c,[name],dest)[0][-1],'unchanged')
   f.write_text(f.read_text()+'Update\n',encoding='utf-8'); c['skills'][name].update(version='2',sha256=m.digest(src))
   m.deploy(m.install_plan(root,c,[name],dest),dest)
   self.assertEqual((dest/name/'SKILL.md').read_text(),f.read_text())
   (dest/name/'SKILL.md').write_text('local change',encoding='utf-8')
   with self.assertRaisesRegex(ValueError,'Local changes'): m.install_plan(root,c,[name],dest)
 def test_pending_fails(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t)
   with self.assertRaisesRegex(ValueError,'not approved'): m.install_plan(root,{'skills':{'sample':{'status':'pending'}}},['sample'],root/'dest')
 def test_unmanaged_collision(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t); src=root/'skills'/'sample'; src.mkdir(parents=True); (src/'SKILL.md').write_text('---\nname: sample\ndescription: Test\n---\n',encoding='utf-8')
   dest=root/'dest'; (dest/'sample').mkdir(parents=True)
   with self.assertRaisesRegex(ValueError,'Unmanaged'): m.install_plan(root,{'skills':{'sample':{'status':'approved','version':'1','sha256':m.digest(src)}}},['sample'],dest)
