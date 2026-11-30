import tempfile, pathlib, time, sys, unittest
from studio.supervisor import Supervisor, settings
from studio.common import read, write

class SupervisorTests(unittest.TestCase):
    def wait(self,s,states):
        for _ in range(300):
            state=s.snapshot()
            if state['state'] in states and not (s.thread and s.thread.is_alive()): return state
            time.sleep(.02)
        self.fail('Job failed to settle: '+str(s.snapshot()))
    def test_progress_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); source=p/'input.wav'; source.touch()
            s=Supervisor(p,[sys.executable,'-u','-c',"print('Starting verify'); print('Progress 259/731')"])
            s.start(source,{})
            final=self.wait(s,{'completed'}); self.assertEqual((final['completed'],final['total']),(259,731)); self.assertEqual(Supervisor(p).snapshot()['state'],'completed')
    def test_pause_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); source=p/'input.wav'; source.touch()
            s=Supervisor(p,[sys.executable,'-u','-c',"import time; print('Starting verify'); print('Progress 1/2'); time.sleep(20)"])
            s.start(source,{})
            for _ in range(150):
                if s.snapshot().get('completed')==1: break
                time.sleep(.02)
            self.assertEqual(s.snapshot().get('completed'),1)
            with self.assertRaises(ValueError): s.start(source,{})
            s.pause(); self.wait(s,{'paused'}); s.command=[sys.executable,'-c',"print('Progress 2/2')"]; s.resume(); self.assertEqual(self.wait(s,{'completed'})['completed'],2)
    def test_interrupted_restart(self):
        with tempfile.TemporaryDirectory() as d:
            s=Supervisor(d); write(s.file,{'state':'running','source':'x'}); self.assertEqual(Supervisor(d).snapshot()['state'],'interrupted')
    def test_invalid_settings(self):
        with self.assertRaises(ValueError): settings({'mode':'maximum','verify_backend':'whisper'})
    def test_bounded_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); source=p/'input.wav'; source.touch()
            s=Supervisor(p,[sys.executable,'-c',"import sys; print('ERROR: verify failed (exit -9)'); sys.exit(1)"])
            s.start(source,{}); final=self.wait(s,{'failed'}); self.assertEqual(final['attempt'],1)
