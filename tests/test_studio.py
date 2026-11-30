import unittest, tempfile, pathlib, wave, subprocess, sys, json, shutil
from studio.logic import chunks, normalize_segments, own, annotate, uncovered, stamp
from studio.common import read, write, ROOT
from studio.exporters import conservative_clean
from benchmark import score

class LogicTests(unittest.TestCase):
    def test_silence(self): self.assertEqual(chunks(100,[]),[])
    def test_chunk_ownership(self):
        w=chunks(40,[{'start':0,'end':40}],20,3); self.assertEqual(len(w),2); self.assertEqual(w[0]['core_end'],w[1]['core_start']); self.assertGreater(w[0]['end'],w[1]['start'])
        r={'start':18,'end':22,'text':'hello po','words':[{'start':18,'end':20,'word':' hello'},{'start':20,'end':22,'word':' po'}]}
        self.assertEqual(own([r],w[0])[0]['text'],'hello'); self.assertEqual(own([r],w[1])[0]['text'],'po')
    def test_global_timestamps(self):
        r=normalize_segments([{'start':1,'end':3,'text':'Hi','words':[{'start':1.1,'end':2,'word':'Hi','probability':.8}]}],{'start':100,'end':110},'whisper')[0]; self.assertEqual(r['start'],101); self.assertEqual(r['words'][0]['end'],102)
    def test_speaker_split(self):
        turns=[{'start':0,'end':1,'speaker':'S1'},{'start':1,'end':2,'speaker':'S2'}]; rows=[{'start':0,'end':2,'text':'Hi po','words':[{'start':0,'end':.9,'word':'Hi'},{'start':1.1,'end':2,'word':' po'}]}]; z=annotate(rows,turns,turns); self.assertEqual([r['speaker'] for r in z],['S1','S2']); self.assertEqual(z[1]['text'],'po'); self.assertFalse(z[0]['overlap_speakers'])
    def test_overlap_three(self):
        turns=[{'start':0,'end':2,'speaker':'S1'},{'start':1,'end':3,'speaker':'S2'},{'start':1.2,'end':1.8,'speaker':'S3'}]; z=annotate([{'start':0,'end':3,'text':'test'}],turns,turns)[0]; self.assertEqual(z['overlap_speakers'],['S1','S2','S3']); self.assertIn('overlap',z['flags'])
    def test_no_fake_overlap(self):
        t=[{'start':0,'end':1,'speaker':'S1'},{'start':1,'end':2,'speaker':'S2'}]; self.assertFalse(annotate([{'start':0,'end':2,'text':'hello'}],t,t)[0]['overlap_speakers'])
    def test_uncovered(self): self.assertEqual(uncovered([{'start':0,'end':10}],[{'start':2,'end':5}]),[{'start':0,'end':2,'reason':'speech_without_text'},{'start':5,'end':10,'reason':'speech_without_text'}])
    def test_stamp_carry(self): self.assertEqual(stamp(59.9999),'00:01:00.000')
    def test_clean_particles(self): self.assertEqual(conservative_clean('Um, hindi naman po.'),'hindi naman po.')
    def test_metrics_permutation(self):
        a=[{'start':0,'end':1,'speaker':'A','text':'hello po'},{'start':1,'end':2,'speaker':'B','text':'opo'}]; b=[dict(a[0],speaker='Y'),dict(a[1],speaker='X')]; r=score(a,b); self.assertEqual(r['wer'],0); self.assertEqual(r['cpwer'],0); self.assertEqual(r['der'],0)
    def test_metrics_missed(self):
        a=[{'start':0,'end':2,'speaker':'A','text':'hello'}]; r=score(a,[]); self.assertEqual(r['wer'],1); self.assertEqual(r['der'],1)
    def test_atomic_json(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'x.json'; write(p,{'taglish':'opo'}); self.assertEqual(read(p),{'taglish':'opo'})
    def test_network_guard(self):
        p=subprocess.run([sys.executable,'-c',"from studio.common import offline; import socket; offline();\ntry: socket.create_connection(('192.0.2.1',443),timeout=.1)\nexcept PermissionError: print('blocked')"],cwd=ROOT,capture_output=True,text=True); self.assertEqual(p.stdout.strip(),'blocked')
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_silence_pipeline_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'silence.wav'
            with wave.open(str(p),'wb') as f: f.setparams((1,2,16000,0,'NONE','not compressed')); f.writeframes(b'\0\0'*16000)
            cmd=[sys.executable,str(ROOT/'transcribe.py'),str(p),'--output',d,'--mode','fast','--analysis','none']; first=subprocess.run(cmd,capture_output=True,text=True); self.assertEqual(first.returncode,0,first.stderr+first.stdout); second=subprocess.run(cmd,capture_output=True,text=True); self.assertEqual(second.returncode,0,second.stderr); self.assertIn('Resumed vad',second.stdout); data=read(next(pathlib.Path(d).glob('silence-*/transcript.json'))); self.assertEqual(data['diarization']['speaker_count'],0); self.assertEqual(data['turns'],[])
if __name__=='__main__': unittest.main()
