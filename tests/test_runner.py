import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import hs2tool as runner


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        (self.root / 'source.txt').write_text('original')
        (self.root / 'stage.py').write_text('from pathlib import Path\nimport sys\nPath(sys.argv[1]).write_text(Path(sys.argv[2]).read_text()+" processed")\n')

    def tearDown(self):
        self.temp.cleanup()

    def task(self, stages=None):
        stages = stages or [{'id': 'fit', 'module': 'fitting', 'engine': 'python', 'script': 'stage.py',
                            'inputs': ['source.txt'], 'outputs': ['out.txt'], 'args': ['out.txt', 'source.txt']}]
        path = self.root / 'task.json'
        path.write_text(json.dumps({'schema_version': 1, 'stages': stages}))
        return path

    def test_chain_and_input_preservation(self):
        first = json.loads(self.task().read_text())['stages'][0]
        second = dict(first, id='rig', module='rigging', depends_on=['fit'], inputs=['out.txt'], outputs=['bound.txt'], args=['bound.txt', 'out.txt'])
        report = runner.execute_task(self.task([first, second]), {})
        self.assertEqual(report['status'], 'complete')
        self.assertEqual((self.root / 'source.txt').read_text(), 'original')
        self.assertEqual((self.root / 'bound.txt').read_text(), 'original processed processed')
        state = json.loads(Path(report['report']).read_text())
        self.assertEqual(len(state['stages']), 2)

    def test_packaging_checks_zip_before_completing_the_stage(self):
        stage = {'id': 'pack', 'module': 'packaging', 'engine': 'python', 'script': 'stage.py',
                 'inputs': [], 'outputs': ['example.zipmod']}
        script = self.root / 'stage.py'
        script.write_text('from pathlib import Path\nPath("example.zipmod").write_bytes(b"not a zip")\n')
        with self.assertRaisesRegex(RuntimeError, 'ZIP verification failed'):
            runner.execute_task(self.task([stage]), {})
        (self.root / 'example.zipmod').unlink()
        script.write_text('from zipfile import ZipFile\nwith ZipFile("example.zipmod","w") as archive:\n'
                          ' archive.writestr("manifest.xml","<manifest><guid>x</guid><name>x</name>'
                          '<version>1</version><author>x</author></manifest>")\n')
        run = runner.execute_task(self.task([stage]), {})
        step = json.loads(Path(run['report']).read_text())['stages'][0]
        check = step['archive_checks']['example.zipmod']
        self.assertEqual(check['local_headers'], 'pass')
        self.assertEqual(check['archive_sha256'], step['outputs']['example.zipmod'])
        self.assertEqual(check['bundles'], 0)

    def test_existing_output_rejected(self):
        (self.root / 'out.txt').write_text('keep')
        with self.assertRaises(FileExistsError):
            runner.execute_task(self.task(), {})
        self.assertEqual((self.root / 'out.txt').read_text(), 'keep')

    def test_escape_rejected_before_run(self):
        data = json.loads(self.task().read_text())['stages']
        data[0]['outputs'] = ['../outside.txt']
        with self.assertRaises(ValueError):
            runner.execute_task(self.task(data), {})

    def test_failed_stage_stops_chain(self):
        (self.root / 'stage.py').write_text('raise RuntimeError("expected failure")\n')
        first = json.loads(self.task().read_text())['stages'][0]
        second = dict(first, id='rig', module='rigging', depends_on=['fit'], inputs=['out.txt'], outputs=['bound.txt'])
        with self.assertRaises(RuntimeError):
            runner.execute_task(self.task([first, second]), {})
        self.assertFalse((self.root / 'bound.txt').exists())
        reports = list((self.root / '_workflow/runs').glob('*/run.json'))
        self.assertEqual(json.loads(reports[0].read_text())['status'], 'failed')

    def test_all_scripts_preflight(self):
        first = json.loads(self.task().read_text())['stages'][0]
        second = dict(first, id='rig', script='missing.py', inputs=['out.txt'], outputs=['bound.txt'])
        with self.assertRaises(FileNotFoundError):
            runner.execute_task(self.task([first, second]), {})
        self.assertFalse((self.root / 'out.txt').exists())

    def test_success_without_output_fails(self):
        (self.root / 'stage.py').write_text('print("done")\n')
        with self.assertRaises(RuntimeError):
            runner.execute_task(self.task(), {})

    def test_mutated_input_detected(self):
        (self.root / 'stage.py').write_text('from pathlib import Path\nPath("source.txt").write_text("changed")\nPath("out.txt").write_text("done")\n')
        with self.assertRaisesRegex(RuntimeError, 'input was modified'):
            runner.execute_task(self.task(), {})

    def test_plan_does_not_run(self):
        plan = runner.execute_task(self.task(), {}, dry_run=True)
        self.assertEqual(plan['stages'][0]['module'], 'fitting')
        self.assertFalse((self.root / 'out.txt').exists())

    def test_search_scoped_to_module(self):
        found = runner.find_knowledge('高跟', 'rigging')
        self.assertTrue(found)
        self.assertTrue(all('/rigging/' in m[1] for m in found))

    def test_only_three_modules_and_two_engines(self):
        self.assertEqual(set(runner.MODULES), {'fitting', 'rigging', 'packaging'})
        for field, expected in [('module', 'Unknown module'), ('engine', 'Unknown engine')]:
            stages = json.loads(self.task().read_text())['stages']
            stages[0][field] = 'unsupported'
            with self.assertRaisesRegex(ValueError, expected):
                runner.load_task(self.task(stages))

    def test_output_parent_not_precreated(self):
        (self.root / 'stage.py').write_text('from pathlib import Path\np=Path("new-build")\nassert not p.exists()\np.mkdir()\n(p/"out.txt").write_text("done")\n')
        stage = json.loads(self.task().read_text())['stages'][0]
        stage['outputs'] = ['new-build/out.txt']
        runner.execute_task(self.task([stage]), {})
        self.assertTrue((self.root / 'new-build/out.txt').is_file())

    def test_module_logs_and_temporary_files_follow_original_blend(self):
        (self.root / 'model.blend').write_text('original blend')
        (self.root / 'stage.py').write_text('import os,json\nfrom pathlib import Path\n'
            'p=Path(os.environ["HS2MOD_WORK_ROOT"])/"probe.json"\n'
            'p.write_text(json.dumps({k:os.environ[k] for k in ("TEMP","TMP","TMPDIR","HS2MOD_TASK_ROOT","BLENDER_USER_CONFIG")}))\n')
        stages=[{'id': m, 'module': m, 'engine': 'python', 'script': 'stage.py',
                 'inputs': [], 'outputs': ['_'+m+'/probe.json']} for m in ('fitting','rigging')]
        path=self.task(stages)
        data=json.loads(path.read_text());data['source_blend']='../model.blend'
        nested=self.root/'_fitting/task.json';nested.parent.mkdir();nested.write_text(json.dumps(data))
        result=runner.execute_task(nested,{})
        for m in ('fitting','rigging'):
            probe=json.loads((self.root/('_'+m)/'probe.json').read_text())
            self.assertEqual(Path(probe['HS2MOD_TASK_ROOT']),self.root)
            self.assertTrue(Path(probe['TEMP']).is_relative_to(self.root/('_'+m)))
            self.assertEqual(probe['TEMP'],probe['TMPDIR'])
            self.assertTrue(Path(probe['BLENDER_USER_CONFIG']).is_relative_to(Path(probe['TEMP'])))
            self.assertTrue((Path(probe['TEMP'])/'process.log').is_file())
        self.assertTrue(Path(result['report']).is_relative_to(self.root/'_workflow'))

    def test_original_blend_protected_even_when_not_stage_input(self):
        original=self.root/'model.blend';original.write_text('original')
        path=self.task();data=json.loads(path.read_text());data['source_blend']='model.blend'
        path.write_text(json.dumps(data))
        (self.root/'stage.py').write_text('from pathlib import Path\nPath("model.blend").write_text("changed")\nPath("out.txt").write_text("done")\n')
        with self.assertRaisesRegex(RuntimeError,'input was modified'):
            runner.execute_task(path,{})

    def test_blender_stage_needs_original_root(self):
        path=self.task();data=json.loads(path.read_text());data['stages'][0]['engine']='blender'
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'source_blend'):
            runner.load_task(path)

    def test_work_placeholder_is_module_specific(self):
        self.assertEqual(runner.expand('${work}/file.json', self.root, {}, 'rigging'),str(self.root/'_rigging')+'/file.json')

    def test_private_asset_lookup_does_not_follow_escape(self):
        path=self.root/'catalog.json'
        path.write_text(json.dumps({'schema_version':1,'assets':[{'path':'../elsewhere','modules':['rigging']}]}))
        with self.assertRaises(ValueError):
            runner.find_assets({'asset_catalog':str(path)},module='rigging')


if __name__ == '__main__':
    unittest.main()
