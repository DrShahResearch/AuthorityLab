"""AuthorityLab: start website, check packaged data, or verify a case from the CLI."""
import argparse,json,sys,webbrowser
from software.engine import readiness,scenario_list,verify_case
from software.server import serve

def main():
    p=argparse.ArgumentParser(description='AuthorityLab: verification research environment')
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--host',default='127.0.0.1',help='Bind locally by default; public exposure is unsupported')
    p.add_argument('--no-browser',action='store_true')
    p.add_argument('--check',action='store_true',help='Validate packaged benchmark and rules')
    p.add_argument('--list',action='store_true',help='List benchmark case IDs')
    p.add_argument('--verify',metavar='CASE_ID',help='Verify an outcome through the command line')
    p.add_argument('--decision',help='Decision string for --verify')
    p.add_argument('--action',help='Action string for --verify')
    p.add_argument('--profile',default='full',choices=['full','pilot','smoke'])
    args=p.parse_args()
    if args.check:
        result=readiness();print(json.dumps(result,indent=2));return 0 if result['ok'] else 1
    if args.list:
        d=scenario_list(args.profile,limit=50);print('\n'.join(x['item_id'] for x in d['items']));print(f"Showing 50 of {d['total']}");return 0
    if args.verify:
        if not args.action or not args.decision:p.error('--verify requires --decision and --action')
        print(json.dumps(verify_case(args.profile,args.verify,{'decision':args.decision,'action':args.action}),indent=2));return 0
    if args.host not in ('127.0.0.1','localhost','::1'):
        p.error('For safety, AuthorityLab binds to localhost only; it has no authentication.')
    if not args.no_browser:
        import threading
        threading.Timer(.7, lambda:webbrowser.open(f'http://127.0.0.1:{args.port}')).start()
    serve(host='127.0.0.1',port=args.port);return 0

if __name__=='__main__':sys.exit(main())
