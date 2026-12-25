// DOM-only binding, separated so real click behavior can be checked without an account.
export function bindAuthUI(document, actions, {autoSignIn=false}={}) {
  let busy = false;
  const status = document.getElementById('status');
  async function run(action) {
    if (busy) return;
    busy = true;
    const buttons = [...document.querySelectorAll('button')];
    for (const button of buttons) button.disabled = true;
    if (status) status.textContent = 'Connecting…';
    try {
      const result = await action();
      if (!result || result.error || !result.data) throw new Error('request failed');
      if (status) status.textContent = result.data.enrolled ? 'Clients enrolled.' : 'Continuing…';
    } catch {
      if (status) status.textContent = 'Could not continue. Try again, or restart the connection from ChatGPT.';
    } finally {
      busy = false;
      for (const button of buttons) button.disabled = false;
    }
  }
  const trusted = (event, action) => event.isTrusted ? run(action) : undefined;
  const signIn = document.getElementById('sign-in');
  signIn?.addEventListener('click', event => trusted(event, actions.signIn));
  document.getElementById('enroll-sign-in')?.addEventListener('click', event => trusted(event, actions.enrollmentSignIn));
  document.getElementById('enroll')?.addEventListener('click', event => trusted(event, actions.enroll));
  for (const button of document.querySelectorAll('[data-consent]')) {
    button.addEventListener('click', event => trusted(event, () => actions.consent(button.dataset.consent === 'allow')));
  }
  // The normal authorization endpoint has already initiated this signed flow.
  // Continue to GitHub directly; preserve explicit owner consent and enrollment clicks.
  if (signIn && autoSignIn) return run(actions.signIn);
}
