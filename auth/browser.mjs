// Entry point for the same-origin login, consent and temporary enrollment pages.
import {createAuthClient} from 'better-auth/client';
import {oauthProviderClient} from '@better-auth/oauth-provider/client';
import {bindAuthUI} from './browser-ui.mjs';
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
const query = new URLSearchParams(window.location.search);
// The server validates the signature on the OAuth query; this check merely
// limits automatic initiation to its normal authorization continuation page.
const autoSignIn = window.location.pathname === '/auth/sign-in' &&
  query.has('sig') && query.has('ba_param');
bindAuthUI(document, {
  signIn: signInWithGitHub,
  consent: chooseConsent,
  enrollmentSignIn: () => authClient.signIn.social({provider:'github',callbackURL:'https://waypoint.403.wtf/auth/enroll'}),
  enroll: async () => {
    const response=await fetch('/auth/enroll',{method:'POST',credentials:'same-origin',
      headers:{'content-type':'application/json'},body:'{}',redirect:'error'});
    if(!response.ok)throw Error('enrollment failed');
    return {data:await response.json()};
  }
}, {autoSignIn});
