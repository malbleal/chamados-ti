// app/static/js/notificacoes.js
"use strict";
/* Sino de notificações em-app (Fase 3).
 *
 * Widget autocontido: injeta o próprio CSS e o botão flutuante em
 * qualquer tela logada. O botão fica FIXO no canto inferior direito
 * (não se move com o scroll) e vive em todas as páginas que carregam
 * este script. Depende apenas do token no localStorage, mesma sessão
 * do app.js — por isso deve ser carregado DEPOIS do app.js
 * (ou do prevencao.js, na tela da Prevenção).
 */
(function () {
  if (!localStorage.getItem("token")) return; // sem sessão, sem sino

  const INTERVALO_POLLING_MS = 20000;

  function cabecalhoAuth() {
    return { Authorization: "Bearer " + localStorage.getItem("token") };
  }

  function paginaAtual(nome) {
    return window.location.pathname.endsWith("/" + nome);
  }

  // ---- Estilos do widget (injetados, para não depender do estilo.css
  // e não brigar com o cache do service worker) ----
  const folha = document.createElement("style");
  folha.id = "sino-estilos";
  folha.textContent = [
    "#sino-botao{position:fixed;right:18px;bottom:18px;z-index:9998;width:56px;height:56px;border:none;border-radius:50%;background:#1d4ed8;color:#fff;font-size:24px;line-height:1;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.35)}",
    "#sino-botao:active{transform:scale(.95)}",
    "#sino-badge{position:absolute;top:-4px;right:-4px;min-width:20px;height:20px;padding:0 5px;border-radius:10px;background:#dc2626;color:#fff;font-size:12px;font-weight:700;display:none;align-items:center;justify-content:center}",
    "#sino-painel{position:fixed;right:12px;bottom:86px;z-index:9998;width:min(92vw,360px);max-height:min(65vh,480px);overflow-y:auto;background:#fff;color:#1f2937;border-radius:14px;box-shadow:0 10px 34px rgba(0,0,0,.35);display:none;font-family:inherit}",
    "#sino-painel.sino_aberto{display:block}",
    ".sino_cabecalho{position:sticky;top:0;display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 14px;background:#fff;border-bottom:1px solid #e5e7eb;font-weight:700}",
    ".sino_cabecalho button{border:none;background:none;color:#1d4ed8;font-size:13px;cursor:pointer;padding:2px 4px}",
    ".sino_item{padding:10px 14px;border-bottom:1px solid #f1f5f9;cursor:pointer}",
    ".sino_item:active{background:#f1f5f9}",
    ".sino_item.sino_nao_lida{background:#eef2ff}",
    ".sino_item strong{display:block;font-size:14px}",
    ".sino_item .sino_conteudo{display:block;font-size:13px;color:#4b5563;margin:3px 0 0}",
    ".sino_item .sino_data{display:block;font-size:11px;color:#9ca3af;margin-top:4px}",
    ".sino_vazio{padding:18px 14px;text-align:center;color:#6b7280;font-size:14px}",
  ].join("\n");
  document.head.appendChild(folha);

  // ---- Estrutura do widget ----
  const botao = document.createElement("button");
  botao.id = "sino-botao";
  botao.type = "button";
  botao.setAttribute("aria-label", "Notificações");
  botao.setAttribute("aria-expanded", "false");
  botao.textContent = "\u{1F514}"; // sino

  const badge = document.createElement("span");
  badge.id = "sino-badge";
  botao.appendChild(badge);

  const painel = document.createElement("div");
  painel.id = "sino-painel";
  painel.setAttribute("role", "dialog");
  painel.setAttribute("aria-label", "Painel de notificações");

  const cabecalho = document.createElement("div");
  cabecalho.className = "sino_cabecalho";
  const tituloPainel = document.createElement("span");
  tituloPainel.textContent = "Notificações";
  const botaoLidas = document.createElement("button");
  botaoLidas.type = "button";
  botaoLidas.textContent = "Marcar todas como lidas";
  cabecalho.appendChild(tituloPainel);
  cabecalho.appendChild(botaoLidas);

  const lista = document.createElement("div");
  lista.id = "sino-lista";

  painel.appendChild(cabecalho);
  painel.appendChild(lista);
  document.body.appendChild(botao);
  document.body.appendChild(painel);

  function atualizarBadge(total) {
    badge.textContent = total > 99 ? "99+" : String(total);
    badge.style.display = total > 0 ? "flex" : "none";
  }

  function itemVazio(texto) {
    const div = document.createElement("div");
    div.className = "sino_vazio";
    div.textContent = texto;
    return div;
  }

  function itemDe(n) {
    const div = document.createElement("div");
    div.className = "sino_item" + (n.lida ? "" : " sino_nao_lida");

    const titulo = document.createElement("strong");
    titulo.textContent = n.titulo;

    div.appendChild(titulo);
    if (n.conteudo) {
      const conteudo = document.createElement("span");
      conteudo.className = "sino_conteudo";
      conteudo.textContent = n.conteudo;
      div.appendChild(conteudo);
    }
    const data = document.createElement("span");
    data.className = "sino_data";
    data.textContent = new Date(n.criado_em).toLocaleString("pt-BR");
    div.appendChild(data);

    div.addEventListener("click", () => aoClicar(n));
    return div;
  }

  // ---- Polling do badge: contador de não lidas a cada 20s ----
  async function buscarContagem() {
    try {
      const resposta = await fetch("/notificacoes/contagem", {
        headers: cabecalhoAuth(),
      });
      if (resposta.status === 401) return; // sessão expirou; a tela cuida disso
      if (!resposta.ok) return;
      const dados = await resposta.json();
      atualizarBadge(dados.nao_lidas);
    } catch (erro) {
      // offline agora; tenta de novo no próximo ciclo
    }
  }

  // ---- Painel ----
  function painelAberto() {
    return painel.classList.contains("sino_aberto");
  }

  function fecharPainel() {
    painel.classList.remove("sino_aberto");
    botao.setAttribute("aria-expanded", "false");
  }

  async function abrirPainel() {
    painel.classList.add("sino_aberto");
    botao.setAttribute("aria-expanded", "true");
    lista.textContent = "";
    lista.appendChild(itemVazio("Carregando..."));
    try {
      const resposta = await fetch("/notificacoes", {
        headers: cabecalhoAuth(),
      });
      if (resposta.status === 401) {
        window.location.href = "/static/index.html";
        return;
      }
      if (!resposta.ok) throw new Error("http");
      const itens = await resposta.json();
      lista.textContent = "";
      if (!itens.length) {
        lista.appendChild(itemVazio("Sem notificações por aqui."));
        return;
      }
      for (const n of itens) lista.appendChild(itemDe(n));
    } catch (erro) {
      lista.textContent = "";
      lista.appendChild(itemVazio("Falha ao carregar notificações."));
    }
    buscarContagem();
  }

  botao.addEventListener("click", () => {
    if (painelAberto()) fecharPainel();
    else abrirPainel();
  });

  // Clique fora do painel/botão fecha o painel
  document.addEventListener("click", (evento) => {
    if (!painelAberto()) return;
    const alvo = evento.target;
    if (painel.contains(alvo) || botao.contains(alvo)) return;
    fecharPainel();
  });

  botaoLidas.addEventListener("click", async () => {
    try {
      const resposta = await fetch("/notificacoes/lidas", {
        method: "POST",
        headers: cabecalhoAuth(),
      });
      if (resposta.ok) {
        atualizarBadge(0);
        for (const el of lista.querySelectorAll(".sino_nao_lida")) {
          el.classList.remove("sino_nao_lida");
        }
      }
    } catch (erro) {
      // tenta de novo no próximo clique
    }
  });

  // ---- Navegação ao clicar numa notificação ----
  // destino "prevencao" leva à tela da Prevenção; destino "chamado"
  // abre o detalhe direto (funções globais do app.js). Se esta página
  // não tem detalhe de chamado, guarda a abertura pendente e leva o
  // usuário à tela certa.
  function abrirChamadoPendente(id) {
    if (
      paginaAtual("admin.html") &&
      typeof abrirDetalheAdmin === "function"
    ) {
      abrirDetalheAdmin(id);
    } else if (
      paginaAtual("chamados.html") &&
      typeof abrirDetalhe === "function"
    ) {
      abrirDetalhe(id);
    }
  }

  function irParaDestino(n) {
    if (n.destino === "prevencao") {
      if (!paginaAtual("prevencao.html")) {
        window.location.href = "/static/prevencao.html";
      }
      return;
    }
    if (n.referencia_id == null) return;
    const nestaPagina =
      (paginaAtual("admin.html") && typeof abrirDetalheAdmin === "function") ||
      (paginaAtual("chamados.html") && typeof abrirDetalhe === "function");
    if (nestaPagina) {
      abrirChamadoPendente(n.referencia_id);
    } else {
      sessionStorage.setItem("sino_abrir_chamado", String(n.referencia_id));
      window.location.href =
        localStorage.getItem("isAdmin") === "1"
          ? "/static/admin.html"
          : "/static/chamados.html";
    }
  }

  async function aoClicar(n) {
    if (!n.lida) {
      fetch("/notificacoes/" + n.id + "/lida", {
        method: "POST",
        headers: cabecalhoAuth(),
      }).catch(() => {});
    }
    fecharPainel();
    irParaDestino(n);
    buscarContagem();
  }

  // Abertura pendente vinda de outra tela (sessionStorage).
  // No DOMContentLoaded, para garantir que o app.js/prevencao.js da
  // página já carregou e as funções globais existem.
  document.addEventListener("DOMContentLoaded", () => {
    const pendente = sessionStorage.getItem("sino_abrir_chamado");
    if (!pendente) return;
    sessionStorage.removeItem("sino_abrir_chamado");
    abrirChamadoPendente(Number(pendente));
  });

  // Arranca o polling e refresca quando o usuário volta para a aba
  buscarContagem();
  setInterval(buscarContagem, INTERVALO_POLLING_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") buscarContagem();
  });
})();