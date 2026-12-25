// Source for future reviewed same-origin bundled login/consent pages.
// This module is not wired, shipped, or loaded by the existing service.
import {createAuthClient} from 'better-auth/client';
import {oauthProviderClient} from '@better-auth/oauth-provider/client';
const authClient = createAuthClient({
  baseURL:'https://waypoint.403.wtf/api/auth',
  plugins:[oauthProviderClient()]
});
export function signInWithGitHub(){
  // Better Auth's OAuth client plugin preserves the signed oauth_query
  // on sign-in continuation. No custom URL redirects or identity parsing.
  return authClient.signIn.social({provider:'github'});
}
export function chooseConsent(approved){
  if(typeof approved!=='boolean')throw Error('Explicit consent decision required');
  return authClient.oauth2.consent({accept:approved});
}
