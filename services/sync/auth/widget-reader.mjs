// Only the service manager supplies this credential; native grants never reach the runtime.
export function createWidgetReader(privateToken) {
 if(typeof privateToken!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(privateToken))throw Error('invalid internal credential');
 return async()=>{
  const response=await fetch('http://127.0.0.1:31121/life-os/widget-stats',{
   headers:{authorization:'Bearer '+privateToken},redirect:'error',signal:AbortSignal.timeout(5000)});
  if(response.status!==200||!response.headers.get('content-type')?.startsWith('application/json'))throw Error('stats unavailable');
  let size=0;const chunks=[];
  for await(const chunk of response.body){size+=chunk.length;if(size>4096)throw Error('stats too large');chunks.push(chunk);}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
 };
}
