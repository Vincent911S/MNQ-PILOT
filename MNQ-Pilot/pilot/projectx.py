"""Official ProjectX transport. Credentials stay in process memory, never in the dashboard.

Read-only by default. The explicit practice adapter rejects XFA/Combine/Live accounts.
Order transport is included for integration testing; server routes never expose it.
"""
import json,os,time,re,threading,math
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from datetime import datetime,timezone
from .domain import Print,TICK
from .credentials import validate_credentials,CredentialInputError
from .projectx_rejection import rejection_diagnostic

class ProjectXError(RuntimeError):
    def __init__(self, message="", *, diagnostic=None):
        super().__init__(message)
        self.diagnostic = diagnostic
class UncertainOrder(ProjectXError): pass

class ProjectX:
    URL='https://api.topstepx.com/api/'
    READ={'Account/search','Contract/available','Contract/search','History/retrieveBars','Order/searchOpen','Order/search','Position/searchOpen','Trade/search'}
    WRITE={'Order/place','Order/modify','Order/cancel','Position/closeContract'}
    def __init__(self,username=None,api_key=None):
        self.username=username or os.environ.get('TOPSTEPX_USERNAME')
        self.api_key=api_key or os.environ.get('TOPSTEPX_API_KEY')
        self.token=None;self.token_time=0;self.last_call=0;self.lock=threading.RLock();self.practice_id=None
    def _request(self,path,payload):
        headers={'Content-Type':'application/json','Accept':'application/json'}
        if self.token:headers['Authorization']='Bearer '+self.token
        try:
            with urlopen(Request(self.URL+path,json.dumps(payload).encode(),headers,method='POST'),timeout=8) as response:
                result=json.load(response)
        except HTTPError as e:
            if path in self.WRITE:raise UncertainOrder(f'Order response uncertain (HTTP {e.code}); reconcile before any retry') from None
            raise ProjectXError(f'ProjectX HTTP {e.code}; request stopped', diagnostic={
                'stage':'http','endpoint':path,'http_status':e.code,'reason':'HTTP_REQUEST_FAILED'}) from None
        except (URLError,TimeoutError,OSError):
            if path in self.WRITE:raise UncertainOrder('Order response uncertain; do not resend automatically') from None
            raise ProjectXError('ProjectX unavailable; request stopped', diagnostic={
                'stage':'transport','endpoint':path,'reason':'TRANSPORT_UNAVAILABLE'}) from None
        if result.get('success') is not True or result.get('errorCode',0)!=0:
            # Do not return raw server messages: they can contain private request details.
            if path=='Auth/loginKey':
                descriptions={
                    3:'InvalidCredentials: TopstepX rejected the supplied username/API-key pair. Input format passed local checks; account/key matching still needs verification.',
                    7:'AgreementsNotSigned: sign in to TopstepX and complete the required agreements.',
                    9:'ApiSubscriptionNotFound: verify that the active ProjectX subscription is linked to this TopstepX profile.',
                    10:'ApiKeyAuthenticationDisabled: contact Topstep/ProjectX support about API-key access.'}
                diagnostic = rejection_diagnostic(path, result)
                code=diagnostic.get('errorCode','unknown')
                diagnostic.update(stage='authentication',reason={3:'AUTH_INVALID_CREDENTIALS',
                    7:'AUTH_AGREEMENTS_REQUIRED',9:'AUTH_SUBSCRIPTION_NOT_FOUND',10:'AUTH_API_KEY_DISABLED'}.get(code,'AUTH_REJECTED'))
                raise ProjectXError(f'Login error {code}. '+descriptions.get(code,'Authentication was rejected; verify API access with Topstep/ProjectX support.'),diagnostic=diagnostic)
            diagnostic = rejection_diagnostic(path, result)
            raise ProjectXError(f"ProjectX rejected {path} (code {diagnostic.get('errorCode','unknown')})",
                                diagnostic=diagnostic)
        return result
    def login(self):
        if not self.username or not self.api_key:raise ProjectXError('Set TOPSTEPX_USERNAME and TOPSTEPX_API_KEY locally')
        try:self.username,self.api_key=validate_credentials(self.username,self.api_key)
        except CredentialInputError as error:raise ProjectXError(str(error)) from None
        result=self._request('Auth/loginKey',{'userName':self.username,'apiKey':self.api_key})
        if not result.get('token'):raise ProjectXError('Authentication returned no token')
        self.token=result['token'];self.token_time=time.monotonic()
    def call(self,path,payload):
        with self.lock:
            if path not in self.READ|self.WRITE:raise ProjectXError('Endpoint is not allowlisted')
            if path in self.WRITE and (self.practice_id is None or payload.get('accountId')!=self.practice_id):
                raise ProjectXError('Order writes require a verified Practice account')
            if not self.token or time.monotonic()-self.token_time>23*3600:self.login()
            delay=.15-(time.monotonic()-self.last_call)
            if delay>0:time.sleep(delay)
            self.last_call=time.monotonic()
            return self._request(path,payload)
    def accounts(self):return self.call('Account/search',{'onlyActiveAccounts':True})['accounts']
    def contracts(self):return self.call('Contract/available',{'live':False})['contracts']
    def select_mnq(self):
        candidates=[c for c in self.contracts() if c.get('activeContract') and (c.get('symbolId')=='F.US.MNQ' or re.match(r'^MNQ[HMUZ]\d',c.get('name','')))]
        if len(candidates)!=1:raise ProjectXError('Could not uniquely identify the active MNQ contract')
        c=candidates[0]
        if c.get('tickSize')!=.25 or c.get('tickValue')!=.5:raise ProjectXError('MNQ contract specifications do not match')
        return c
    def verify_practice(self,account_id):
        account=next((a for a in self.accounts() if a['id']==account_id),None)
        if not account or not account.get('simulated') or not account.get('canTrade'):raise ProjectXError('Account is not an active simulated Practice account')
        name=account.get('name','').lower()
        if 'practice' not in name or any(x in name for x in ['xfa','express','combine','live','funded']):
            raise ProjectXError('This release refuses orders on XFA, Combine and Live accounts')
        if os.environ.get('PILOT_PRACTICE_ORDERS')!='YES':raise ProjectXError('Practice order writes are not enabled locally')
        self.practice_id=account_id
        return account
    def open_orders(self,account_id):return self.call('Order/searchOpen',{'accountId':account_id})['orders']
    def positions(self,account_id):return self.call('Position/searchOpen',{'accountId':account_id})['positions']
    def bracket(self,account_id,contract_id,plan,tag):
        """One native OCO bracket. Never interprets an orderId as proof of acceptance."""
        if plan['side'] not in (-1,1) or not isinstance(plan['quantity'],int) or not 1<=plan['quantity']<=50:
            raise ProjectXError('Invalid side or quantity')
        if (plan['entry']-plan['stop'])*plan['side']<=0 or (plan['target']-plan['entry'])*plan['side']<=0:
            raise ProjectXError('Stop and target must be on the correct sides of entry')
        if any(not isinstance(plan[k],(float,int)) or not math.isfinite(plan[k]) or abs(plan[k]/TICK-round(plan[k]/TICK))>1e-6 for k in ['entry','stop','target']):
            raise ProjectXError('Bracket prices must be finite and tick aligned')
        stop_ticks=round(abs(plan['entry']-plan['stop'])/TICK)
        target_ticks=round(abs(plan['target']-plan['entry'])/TICK)
        if stop_ticks<1 or target_ticks<1 or plan['quantity']<1:raise ProjectXError('Invalid bracket')
        return self.call('Order/place',{'accountId':account_id,'contractId':contract_id,'type':1,
            'side':0 if plan['side']==1 else 1,'size':plan['quantity'],'limitPrice':plan['entry'],
            # Provider requires the stop offset below entry for a long; the
            # absolute distance still drives geometry validation above.
            'customTag':tag,'stopLossBracket':{'ticks':-plan['side']*stop_ticks,'type':4},
            'takeProfitBracket':{'ticks':plan['side']*target_ticks,'type':1}})
    def tighten_stop(self,account_id,order,new_price):
        if order.get('type')!=4 or order.get('stopPrice') is None:raise ProjectXError('Only a known stop may be tightened')
        old=order['stopPrice'];is_sell=order['side']==1
        if (is_sell and new_price<old) or (not is_sell and new_price>old):raise ProjectXError('Stop widening is prohibited')
        if abs(new_price/TICK-round(new_price/TICK))>1e-6:raise ProjectXError('Stop is not tick aligned')
        return self.call('Order/modify',{'accountId':account_id,'orderId':order['id'],'stopPrice':new_price})

class TradeStream:
    """SignalR JSON protocol over TLS WebSocket. Connection loss invokes a fail-closed callback."""
    SUBSCRIPTION_TIMEOUT=15
    PRE_ACK_MAX_PRINTS=1000
    PRE_ACK_MAX_BYTES=1024*1024
    def __init__(self,client,contract,on_print,on_status,on_fault,on_disconnect=None,on_epoch=None):
        self.client=client;self.contract=contract;self.on_print=on_print;self.on_status=on_status;self.on_fault=on_fault
        self.stop_event=threading.Event();self.ws=None
        self.on_disconnect=on_disconnect or on_fault
        self.on_epoch=on_epoch or (lambda: None)
    def stop(self):
        self.stop_event.set()
        if self.ws:self.ws.close()
    def run(self):
        try:import websocket
        except ImportError:self.on_fault('Install requirements.txt to connect live market data');return
        while not self.stop_event.is_set():
            try:
                if not self.client.token or time.monotonic()-self.client.token_time>23*3600:self.client.login()
                if self.stop_event.is_set():break
                # The token is sent as a header, not logged or placed in the dashboard URL.
                self.ws=websocket.create_connection('wss://rtc.topstepx.com/hubs/market',header={'Authorization':'Bearer '+self.client.token},timeout=15,enable_multithread=True)
                # stop() may have run before the blocking socket creation returned.
                # The finally block owns closing that late-created socket.
                if self.stop_event.is_set():break
                self.ws.send('{"protocol":"json","version":1}\x1e')
                buffer='';handshaken=False;subscribed=False;subscription_deadline=None
                pre_ack=[];pre_ack_bytes=0
                last_ping=time.monotonic();last_frame=time.monotonic()
                while not self.stop_event.is_set():
                    if time.monotonic()-self.client.token_time>23*3600:raise ProjectXError('Refreshing market-data session')
                    if subscription_deadline is not None and not subscribed and time.monotonic()>=subscription_deadline:
                        raise ProjectXError('Trade subscription acknowledgement timeout')
                    try:raw=self.ws.recv()
                    except websocket.WebSocketTimeoutException:
                        if subscription_deadline is not None and not subscribed and time.monotonic()>=subscription_deadline:
                            raise ProjectXError('Trade subscription acknowledgement timeout')
                        if time.monotonic()-last_frame>30:raise ProjectXError('Market stream heartbeat timeout')
                        self.ws.send('{"type":6}\x1e');continue
                    if self.stop_event.is_set():break
                    if subscription_deadline is not None and not subscribed and time.monotonic()>=subscription_deadline:
                        raise ProjectXError('Trade subscription acknowledgement timeout')
                    if not raw:raise ProjectXError('Market stream closed')
                    last_frame=time.monotonic()
                    buffer+=raw.decode() if isinstance(raw,bytes) else raw
                    while '\x1e' in buffer:
                        item,buffer=buffer.split('\x1e',1)
                        if not item:continue
                        msg=json.loads(item)
                        if not handshaken:
                            if msg.get('error'):raise ProjectXError('Market stream handshake rejected')
                            handshaken=True
                            self.ws.send(json.dumps({'type':1,'invocationId':'trades','target':'SubscribeContractTrades','arguments':[self.contract]})+'\x1e')
                            subscription_deadline=time.monotonic()+self.SUBSCRIPTION_TIMEOUT
                            continue
                        if msg.get('type')==3 and msg.get('invocationId')=='trades':
                            if 'error' in msg:raise ProjectXError('Trade subscription rejected')
                            if not subscribed:
                                subscribed=True
                                if self.stop_event.is_set():break
                                self.on_epoch()
                                if self.stop_event.is_set():break
                                self.on_status('Connected; waiting for trade prints')
                                for trade in pre_ack:
                                    if self.stop_event.is_set():break
                                    self.on_print(trade)
                                pre_ack.clear();pre_ack_bytes=0
                            continue
                        if msg.get('type')==7:raise ProjectXError('Server closed market stream')
                        if msg.get('type')==1 and msg.get('target')=='GatewayTrade':
                            args=msg.get('arguments',[])
                            if len(args)!=2 or args[0]!=self.contract:continue
                            events=args[1] if isinstance(args[1],list) else [args[1]]
                            if not subscribed:
                                pre_ack_bytes+=len(item.encode('utf-8'))
                                if len(pre_ack)+len(events)>self.PRE_ACK_MAX_PRINTS or pre_ack_bytes>self.PRE_ACK_MAX_BYTES:
                                    raise ProjectXError('Trade subscription pre-ack buffer overflow')
                                for x in events:
                                    pre_ack.append(Print(x['timestamp'],float(x['price']),int(x['volume']),1 if x.get('type')==0 else -1 if x.get('type')==1 else 0))
                                continue
                            for x in events:
                                if self.stop_event.is_set():break
                                self.on_print(Print(x['timestamp'],float(x['price']),int(x['volume']),1 if x.get('type')==0 else -1 if x.get('type')==1 else 0))
                    if time.monotonic()-last_ping>=10:self.ws.send('{"type":6}\x1e');last_ping=time.monotonic()
            except Exception:
                if not self.stop_event.is_set():self.on_disconnect('Market stream interrupted; waiting for reconnect and fresh data')
            finally:
                if self.ws:self.ws.close()
            self.stop_event.wait(5)
