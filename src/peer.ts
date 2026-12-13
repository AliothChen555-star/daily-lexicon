import { checkBackupSize } from './engine';

type Role = 'offer' | 'answer';
const invalid = '配对信息无效或已过期，请重新生成。';
const chunkSize = 16 * 1024;
const lifetime = 5 * 60 * 1000;

// Only send bounded data-channel parameters. Never pass pasted SDP to WebRTC.
function localHost(host:string) {
  if (/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\.local$/i.test(host)) return true;
  const parts = host.split('.').map(Number);
  return parts.length===4 && parts.join('.')===host && parts.every(n=>Number.isInteger(n) && n>=0 && n<256) &&
    (parts[0]===10 || (parts[0]===172 && parts[1]>=16 && parts[1]<=31) || (parts[0]===192 && parts[1]===168));
}
export function signalFromSdp(sdp:string,role:Role,now=Date.now()) {
  const field = (name:string)=>sdp.split(/\r?\n/).find(s=>s.startsWith(name))?.slice(name.length);
  const peers:string[] = [];
  for (const line of sdp.split(/\r?\n/)) {
    const match = line.match(/^a=candidate:\S+ 1 udp \d+ (\S+) (\d+) typ host(?: |$)/i);
    if (match && localHost(match[1])) peers.push(match[1]+' '+match[2]);
  }
  if (!peers.length) throw new Error('没有可用的局域网地址，请连接同一网络或改用文件备份。');
  const signal = 'DL1.'+btoa(JSON.stringify([role,now,field('a=ice-ufrag:'),field('a=ice-pwd:'),
    field('a=fingerprint:sha-256 '),peers.slice(0,8)]));
  parseSignal(signal,role,now);
  return signal;
}
export function parseSignal(text:string,role:Role,now=Date.now()):RTCSessionDescriptionInit {
  try {
    if (text.length>4096 || !/^DL1\.[\w+/]+=*$/.test(text)) throw Error();
    const data:unknown = JSON.parse(atob(text.slice(4)));
    if (!Array.isArray(data) || data.length!==6) throw Error();
    const [type,time,user,password,print,hosts] = data;
    if (role!==type || !Number.isSafeInteger(time) || now-time>=lifetime || time-now>60000 ||
        typeof user!=='string' || !/^[\w+/]{4,64}$/.test(user) ||
        typeof password!=='string' || !/^[\w+/]{22,128}$/.test(password) ||
        typeof print!=='string' || !/^(?:[a-f0-9]{2}:){31}[a-f0-9]{2}$/i.test(print) ||
        !Array.isArray(hosts) || !hosts.length || hosts.length>8) throw Error();
    const candidates = hosts.map((item,i)=>{
      if (typeof item!=='string' || !/^\S+ [1-9]\d{0,4}$/.test(item)) throw Error();
      const [address,port] = item.split(' ');
      if (!localHost(address) || +port>65535 || +port<1024) throw Error();
      return 'a=candidate:'+(i+1)+' 1 udp '+(2122260223-i)+' '+address+' '+port+' typ host';
    });
    const sdp = ['v=0','o=- 1 2 IN IP4 127.0.0.1','s=-','t=0 0','a=group:BUNDLE 0',
      'm=application 9 UDP/DTLS/SCTP webrtc-datachannel','c=IN IP4 0.0.0.0',
      'a=ice-ufrag:'+user,'a=ice-pwd:'+password,'a=fingerprint:sha-256 '+print,
      'a=setup:'+(role==='offer'?'actpass':'active'),'a=mid:0','a=sctp-port:5000',
      'a=max-message-size:65536',...candidates,'a=end-of-candidates',''].join('\r\n');
    return {type:role,sdp};
  } catch {throw new Error(invalid);}
}

export class ChunkReceiver {
  private bytes?:Uint8Array;
  private offset=0;
  start(size:number) {
    if (this.bytes || !Number.isSafeInteger(size) || size<1) throw new Error(invalid);
    checkBackupSize(size);
    this.bytes=new Uint8Array(size);
  }
  push(chunk:ArrayBuffer) {
    if (!this.bytes || !(chunk instanceof ArrayBuffer) || !chunk.byteLength ||
        chunk.byteLength>chunkSize || chunk.byteLength+this.offset>this.bytes.length) throw new Error(invalid);
    this.bytes.set(new Uint8Array(chunk),this.offset);
    this.offset+=chunk.byteLength;
    if (this.offset===this.bytes.length) return new TextDecoder('utf-8',{fatal:true}).decode(this.bytes);
  }
}

type Callbacks = {
  verify:(number:string)=>void;
  received:(text:string)=>void;
  delivered:()=>void;
  error:(message:string)=>void;
};

export class BackupPeer {
  private connection = new RTCPeerConnection({iceServers:[]});
  private channel = this.connection.createDataChannel('lexicon',{negotiated:true,id:0,ordered:true});
  private expiry = setTimeout(()=>this.fail('本次传送已超时，请重新配对。'),lifetime);
  private offer='';
  private answer='';
  private closed=false;
  private verified=false;
  private sent=false;
  constructor(private role:Role,private callbacks:Callbacks) {
    const receiver = new ChunkReceiver();
    this.channel.binaryType='arraybuffer';
    this.channel.onopen=()=>void this.compare().catch(()=>this.fail(invalid));
    this.channel.onclose=()=>this.fail('传送已中断，原档案未改变。');
    this.channel.onerror=()=>this.fail('传送失败，请重新配对。');
    this.connection.onconnectionstatechange=()=>{
      if (this.connection.connectionState==='failed') this.fail('连接失败，请检查两台设备的网络或改用文件备份。');
    };
    this.channel.onmessage=({data})=>{
      if (this.closed) return;
      try {
        if (role==='offer') {
          if (data!=='received' || !this.sent) throw new Error(invalid);
          callbacks.delivered();
          this.close();
        } else if (typeof data==='string') {
          if (!/^[1-9]\d{0,7}$/.test(data)) throw new Error(invalid);
          receiver.start(Number(data));
        } else {
          const result = receiver.push(data);
          if (result!==undefined) {
            callbacks.received(result); // Validate and show the import prompt before acknowledging receipt.
            this.channel.send('received');
          }
        }
      } catch {this.fail('收到的备份不完整、过大或不兼容，原档案未改变。');}
    };
  }
  private async compare() {
    const transcript = new TextEncoder().encode(this.offer+'|'+this.answer);
    const hash = await crypto.subtle.digest('SHA-256',transcript);
    if (this.closed) return;
    this.verified=true;
    const digits=String(new DataView(hash).getUint32(0)%100000000).padStart(8,'0');
    this.callbacks.verify(digits.slice(0,4)+' '+digits.slice(4));
  }
  async begin(invite?:string) {
    const pc=this.connection;
    if (this.role==='answer') {
      this.offer=invite?.trim() ?? '';
      await pc.setRemoteDescription(parseSignal(this.offer,'offer'));
    }
    await pc.setLocalDescription(this.role==='answer'? await pc.createAnswer():await pc.createOffer());
    if (pc.iceGatheringState!=='complete') await new Promise<void>((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error('无法获取局域网地址。')),10000);
      pc.onicegatheringstatechange=()=>{
        if (pc.iceGatheringState==='complete') {clearTimeout(timer);resolve();}
      };
    });
    const signal = signalFromSdp(pc.localDescription!.sdp,this.role);
    if (this.role==='offer') this.offer=signal;
    else this.answer=signal;
    return signal;
  }
  async connect(answer:string) {
    this.answer=answer.trim();
    await this.connection.setRemoteDescription(parseSignal(this.answer,'answer'));
  }
  async send(text:string) {
    if (!this.verified || this.sent || this.role!=='offer' || this.closed) throw new Error(invalid);
    const data=new TextEncoder().encode(text);
    checkBackupSize(data.byteLength);
    this.sent=true;
    this.channel.send(String(data.byteLength));
    for (let i=0; i<data.length; i+=chunkSize) {
      while (this.channel.bufferedAmount>256*1024 && !this.closed) await new Promise(resolve=>setTimeout(resolve,25));
      if (this.closed) return;
      this.channel.send(data.slice(i,i+chunkSize));
    }
  }
  private fail(message:string) {
    if (!this.closed) { this.close(); this.callbacks.error(message); }
  }
  close() {
    this.closed=true;
    clearTimeout(this.expiry);
    this.channel.close();
    this.connection.close();
  }
}
