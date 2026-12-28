// Exact native-vs-OAuth credential-class selection for the existing widget gateway.
// Never fall back from a native credential to another verifier; neither verifier is
// permitted to supply an MCP grant. Native use stays disabled in service.mjs.
export function createWidgetVerifier({verifyOAuth, verifyNative, nativeEnabled=false}) {
 if(typeof verifyOAuth!=='function'||typeof verifyNative!=='function')throw Error('widget verifiers required');
 return async function verify(values) {
  if(!Array.isArray(values)||values.length!==1||typeof values[0]!=='string')return null;
  const header=values[0];
  if(!header.startsWith('Bearer '))return null;
  const token=header.slice(7);
  if(/^wpn_/i.test(token)){
   if(nativeEnabled!==true||!/^wpn_[A-Za-z0-9_-]{43}$/.test(token))return null;
   return await verifyNative(values); // same verified owner/audience/scope contract, no fallback
  }
  return await verifyOAuth(values);
 };
}
