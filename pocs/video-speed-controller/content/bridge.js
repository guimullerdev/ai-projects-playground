// Conversa com o background. Depois que a extensão é atualizada, o script antigo
// continua na aba sem acesso a chrome.runtime e sendMessage lança exceção; nesse
// caso a velocidade continua funcionando só localmente.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});

  async function send(message) {
    try {
      if (!chrome.runtime?.id) return null;
      return await chrome.runtime.sendMessage(message);
    } catch {
      return null;
    }
  }

  VSC.bridge = { send };
})(globalThis);
