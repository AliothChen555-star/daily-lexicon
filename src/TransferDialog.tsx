import { useEffect, useRef, useState } from 'react';
import { Dialog } from './components';
import { BackupPeer } from './peer';

type Props = { read:()=>Promise<string>; receive:(text:string)=>void; close:()=>void };
export function TransferDialog({read,receive,close}:Props) {
  const peer = useRef<BackupPeer|null>(null);
  const [step,setStep] = useState<'start'|'waiting'|'offer'|'answer'|'verify'|'sending'|'sent'|'error'>('start');
  const [signal,setSignal] = useState('');
  const [input,setInput] = useState('');
  const [sender,setSender] = useState(false);
  const [code,setCode] = useState('');
  const [error,setError] = useState('');
  const [copyNote,setCopyNote] = useState('复制');
  useEffect(()=>()=>{ peer.current?.close(); peer.current=null; },[]);
  const fail = (reason:unknown)=>{
    peer.current?.close();
    peer.current=null;
    setError(reason instanceof Error && !(reason instanceof DOMException) ? reason.message :
      '无法完成配对，请检查局域网连接，或改用文件备份。');
    setStep('error');
  };
  async function start(send:boolean) {
    if (peer.current) return;
    setStep('waiting'); setSender(send);
    try {
      const active=new BackupPeer(send?'offer':'answer',{
        verify:number=>{setCode(number);setStep('verify');},
        received:receive, delivered:()=>setStep('sent'), error:message=>fail(new Error(message)),
      });
      peer.current=active;
      const value=await active.begin(input);
      if (peer.current!==active) return;
      setSignal(value); setInput(''); setStep(send?'offer':'answer');
    } catch(e) {fail(e);}
  }
  async function connect() {
    setStep('waiting');
    try {await peer.current?.connect(input);} catch(e) {fail(e);}
  }
  async function transfer() {
    setStep('sending');
    try {
      const text=await read();
      await peer.current?.send(text);
    } catch(e) {fail(e);}
  }
  async function copy() {
    try {await navigator.clipboard.writeText(signal); setCopyNote('已复制');}
    catch {setCopyNote('请选中文本复制');}
  }
  const textbox=(label:string)=><label>{label}<textarea rows={2} value={input} spellCheck={false}
      autoComplete="off" maxLength={4096} onChange={event=>setInput(event.target.value)}/></label>;
  return <Dialog title="局域网传送" onClose={close}>
    <div className="transfer-panel">
      {step==='start' && <>
        <p>两台设备连到同一局域网。配对信息含本地连接地址，五分钟内有效，只发给自己的另一台设备。</p>
        <section><h3>从本机发送</h3><p>把邀请复制到接收端，再将对方的应答贴回这里。</p>
          <button className="secondary" onClick={()=>void start(true)}>生成邀请</button></section>
        <section><h3>接收到本机</h3>{textbox('对方的邀请')}
          <button className="secondary" disabled={!input.trim()} onClick={()=>void start(false)}>生成应答</button></section>
      </>}
      {(step==='offer' || step==='answer') && <>
        <p>{sender?'将邀请交给接收设备，再粘贴对方生成的应答。':'将应答交给发送设备，保持此页打开，等待对方连接。'}</p>
        <label>{sender?'本机邀请':'本机应答'}<textarea rows={3} spellCheck={false} readOnly value={signal} onFocus={e=>e.target.select()}/></label>
        <button className="secondary" onClick={()=>void copy()}>{copyNote}</button>
        {sender && <section>{textbox('对方的应答')}
          <button className="primary" disabled={!input.trim()} onClick={()=>void connect()}>连接设备</button></section>}
      </>}
      {step==='waiting' && <p role="status">正在建立连接，请保持此页打开。</p>}
      {step==='verify' && <>
        <p>请当面核对两台设备的数字。如有不同，请关闭窗口。</p>
        <strong className="peer-code" aria-label="核对码">{code}</strong>
        {sender?<><p>将发送全部学习记录、设置、笔记和收藏。接收方确认导入后才会写入档案。</p>
          <button className="primary" onClick={()=>void transfer()}>核对一致，发送备份</button></>:
          <p>等待对方发送。收到后可查看备份摘要，再决定是否导入。</p>}
      </>}
      {step==='sending' && <p role="status">正在传送备份，请保持此页打开。</p>}
      {step==='sent' && <p role="status">对方已收到备份，正在等待导入确认。</p>}
      {step==='error' && <p role="alert">{error}</p>}
    </div>
  </Dialog>;
}
