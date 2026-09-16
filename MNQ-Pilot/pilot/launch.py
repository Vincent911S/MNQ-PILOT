"""Local credential prompts and Windows keep-awake wrapper. Nothing is saved."""
import sys,os,ctypes,time
from datetime import datetime,time as dtime,timezone,timedelta,date
from .domain import NY
from .credentials import collect_credentials,CredentialInputError
from .projectx import ProjectXError

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'data'
    if mode not in ('data','practice'):raise SystemExit('Mode must be data or practice')
    print('TopstepX credentials are used locally and are not written to disk.')
    try:
        username,key=collect_credentials()
        os.environ['TOPSTEPX_USERNAME']=username
        os.environ['TOPSTEPX_API_KEY']=key
        del key
        if os.name=='nt':ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        if mode=='practice':
            print('\nEXPERIMENTAL PRACTICE-ONLY RUNNER. XFA, Combine and Live accounts are rejected.')
            print('Enable Auto OCO Brackets in the Practice account. Use a fresh, flat Practice account exclusively.')
            print('Review the session calendar and configure news blackouts/early closes in config.json first.')
            os.environ['PILOT_PRACTICE_ACCOUNT_ID']=input('Practice account ID (from preflight): ').strip()
            day=input('Reviewed New York session date (YYYY-MM-DD): ').strip();selected=date.fromisoformat(day)
            now=datetime.now(NY)
            if selected<now.date() or selected>now.date()+timedelta(days=3):raise SystemExit('Choose today or a session within the next three days')
            if input('Type PRACTICE to enable simulated broker orders: ').strip()!='PRACTICE':raise SystemExit('No orders enabled')
            os.environ['PILOT_PRACTICE_ORDERS']='YES';os.environ['PILOT_REVIEWED_SESSION_DATE']=day
            start=datetime.combine(selected,dtime(9,20),NY)
            if now<start:
                print('Waiting until 09:20 New York time. Keep this window open; Ctrl+C cancels.')
                while datetime.now(NY)<start:time.sleep(min(30,max(0,(start-datetime.now(NY)).total_seconds())))
            from .practice import main as practice_main
            practice_main()
        else:
            from .projectx import ProjectX
            api=ProjectX();accounts=api.accounts()
            print('\nAccount discovery (no orders):')
            for a in accounts:print(a.get('id'),a.get('name'),'simulated='+str(a.get('simulated')))
            print('Opening local paper dashboard. Choose Connect TopstepX data, then Resume entries after warm-up.')
            from .server import main as server_main
            sys.argv=[sys.argv[0]];server_main()
    except (ProjectXError,CredentialInputError) as error:
        print('\nConnection stopped:',str(error))
        print('No API key was saved. You may share this error message and the character count, but never the key.')
    except KeyboardInterrupt:
        print('\nCancelled.')
    finally:
        for key in ['TOPSTEPX_USERNAME','TOPSTEPX_API_KEY','PILOT_PRACTICE_ORDERS','PILOT_PRACTICE_ACCOUNT_ID','PILOT_REVIEWED_SESSION_DATE']:os.environ.pop(key,None)
        if os.name=='nt':ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)

if __name__=='__main__':main()
