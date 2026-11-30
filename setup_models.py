#!/usr/bin/env python3
"""Explicit online setup only. No recording paths are accepted."""
import argparse, os, shutil
from studio.common import MODELS, REPOS, write, read

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--models',nargs='+',choices=[*REPOS,'yamnet','all'],default=['whisper','turbo','moss','qwen','diar','llm']); p.add_argument('--refresh',action='store_true'); args=p.parse_args()
    from huggingface_hub import HfApi, snapshot_download
    names=[*REPOS,'yamnet'] if 'all' in args.models else args.models
    MODELS.mkdir(exist_ok=True)
    for name in names:
        dest=MODELS/name; marker=dest/'.studio-model.json'
        if marker.exists() and not args.refresh:
            print('Already prepared:',name); continue
        if marker.exists(): marker.unlink()
        print('Preparing',name,flush=True)
        if name=='yamnet':
            import tensorflow_hub as hub
            url='https://tfhub.dev/google/yamnet/1'; src=hub.resolve(url)
            shutil.copytree(src,dest,dirs_exist_ok=True); write(marker,{'repo':url,'revision':'1'})
        else:
            repo=REPOS[name]; token=os.getenv('HF_TOKEN') or os.getenv('HUGGINGFACE_TOKEN') or None
            rev=HfApi().model_info(repo,token=token).sha
            snapshot_download(repo_id=repo,revision=rev,local_dir=dest,token=token)
            write(marker,{'repo':repo,'revision':rev})
    print('Setup finished. Run python transcribe.py --doctor, then disconnect network for processing.')
if __name__=='__main__': main()
