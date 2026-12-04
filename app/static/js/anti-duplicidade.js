"use strict";
// ---- Anti-duplicidade de envio ----
// Impede registros duplicados quando o botão "Abrir chamado" (chamados) ou
// "Publicar" (Prevenção) é clicado mais de uma vez.
//
// Funciona sem alterar app.js nem prevencao.js: um ouvinte na fase de captura
// do document recebe o "submit" ANTES dos ouvintes dos formulários. Se já há
// um envio em andamento, o novo é descartado. O envio só é liberado quando a
// mensagem do próprio formulário vira sucesso ("ok") ou erro ("erro"), ou
// após o tempo limite de segurança.
(function () {
  // id do formulário -> id do parágrafo onde a tela mostra o resultado
  const FORMULARIOS = {
    "form-novo-chamado": "msg-novo",
    "form-prevencao": "msg-prevencao",
  };
  const TEMPO_LIMITE_MS = 90000;
  const emEnvio = {}; // id do formulário -> estado do envio em andamento

  function liberar(idForm) {
    const estado = emEnvio[idForm];
    if (!estado) return;
    estado.observador.disconnect();
    clearTimeout(estado.temporizador);
    delete emEnvio[idForm];
    for (const botao of estado.botoes) {
      botao.disabled = false;
      botao.textContent = estado.textos.get(botao);
    }
  }

  document.addEventListener(
    "submit",
    (evento) => {
      const form = evento.target;
      const idMsg = form && FORMULARIOS[form.id];
      if (!idMsg) return;

      // Já existe um envio em andamento: descarta este.
      if (emEnvio[form.id]) {
        evento.preventDefault();
        evento.stopImmediatePropagation();
        return;
      }

      const botoes = Array.from(form.querySelectorAll('button[type="submit"]'));
      const textos = new Map();
      for (const botao of botoes) {
        textos.set(botao, botao.textContent);
        botao.disabled = true;
        botao.textContent = "Enviando...";
      }

      const paragrafoMsg = document.getElementById(idMsg);
      const observador = new MutationObserver(() => {
        if (
          paragrafoMsg.classList.contains("ok") ||
          paragrafoMsg.classList.contains("erro")
        ) {
          liberar(form.id);
        }
      });
      if (paragrafoMsg) {
        observador.observe(paragrafoMsg, {
          childList: true,
          characterData: true,
          subtree: true,
          attributes: true,
          attributeFilter: ["class"],
        });
      }

      emEnvio[form.id] = {
        botoes,
        textos,
        observador,
        temporizador: setTimeout(() => liberar(form.id), TEMPO_LIMITE_MS),
      };
    },
    true // fase de captura: roda antes dos ouvintes de app.js e prevencao.js
  );
})();