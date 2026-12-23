'use strict';
(() => {
  const open = document.getElementById('install');
  const dialog = document.getElementById('installDialog');
  const install = document.getElementById('nativeInstall');
  const standalone = matchMedia('(display-mode: standalone)');
  let prompt;
  const update = () => { open.hidden = standalone.matches || Boolean(navigator.standalone); };
  update();
  standalone.addEventListener?.('change', update);
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    prompt = event;
    install.hidden = false;
  });
  open.onclick = () => {
    stopMicrophones();
    dialog.showModal();
  };
  document.getElementById('closeInstall').onclick = () => dialog.close();
  install.onclick = async () => {
    if (!prompt) return;
    const current = prompt;
    prompt = null;
    install.hidden = true;
    try {
      await current.prompt();
      if ((await current.userChoice).outcome === 'accepted') dialog.close();
    } catch { /* Las instrucciones siguen disponibles si el navegador cancela. */ }
  };
  window.addEventListener('appinstalled', () => {
    open.hidden = true;
    dialog.close();
  });
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/web/sw.js', {scope:'/web/',updateViaCache:'none'}).catch(() => {});
  }
})();
