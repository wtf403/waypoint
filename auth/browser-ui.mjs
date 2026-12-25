// DOM-only binding, separated so real click behavior can be checked without an account.
export function bindAuthUI(document, actions) {
  let busy = false;
  const status = document.getElementById('status');
  async function run(event, action) {
    if (!event.isTrusted || busy) return;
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
  document.getElementById('sign-in')?.addEventListener('click', event => run(event, actions.signIn));
  document.getElementById('enroll-sign-in')?.addEventListener('click', event => run(event, actions.enrollmentSignIn));
  document.getElementById('enroll')?.addEventListener('click', event => run(event, actions.enroll));
  for (const button of document.querySelectorAll('[data-consent]')) {
    button.addEventListener('click', event => run(event, () => actions.consent(button.dataset.consent === 'allow')));
  }
}
