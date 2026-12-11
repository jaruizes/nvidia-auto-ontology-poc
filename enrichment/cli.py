import argparse, json, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from lab_client import Client
from adapter import apply
def main():
    p=argparse.ArgumentParser();p.add_argument("--apply",action="store_true");a=p.parse_args()
    c=Client();c.login()
    print(json.dumps(apply(c,a.apply,ROOT/"lab/knowledge"/time.strftime("%Y%m%d-%H%M%S")),indent=2))
if __name__=="__main__":main()
