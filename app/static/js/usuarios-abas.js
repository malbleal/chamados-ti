"use strict";
// ---- Abas da área de Usuários (lista / novo usuário) ----
// Arquivo NOVO e autocontido: cuida somente da troca de abas na seção
// de usuários do admin, no mesmo padrão das abas da Prevenção.
// Não exige nenhuma alteração no app.js — e funciona junto com ele:
// se o app.js já tiver a lógica de abas aplicada, os cliques apenas
// passam a ser processados duas vezes, com o mesmo resultado.
(function () {
  const secao = document.getElementById("secao-usuarios-admin");
  if (!secao) return;

  const botoes = secao.querySelectorAll(".aba-prevencao");
  const paineis = {
    lista: document.getElementById("aba-lista-usuarios"),
    novo: document.getElementById("aba-novo-usuario"),
  };

  function alternarAba(nome) {
    botoes.forEach((botao) => {
      const ativo = botao.dataset.aba === nome;
      botao.classList.toggle("ativa", ativo);
      botao.setAttribute("aria-selected", ativo ? "true" : "false");
    });
    for (const chave in paineis) {
      if (paineis[chave]) {
        paineis[chave].classList.toggle("ativa", chave === nome);
      }
    }
    if (nome === "lista" && typeof carregarUsuarios === "function") {
      carregarUsuarios();
    }
  }

  // Troca de aba pelos botões
  botoes.forEach((botao) => {
    botao.addEventListener("click", () => alternarAba(botao.dataset.aba));
  });

  // Ao entrar na aba de criação, garante o select de unidades preenchido
  botoes.forEach((botao) => {
    if (botao.dataset.aba !== "novo") return;
    botao.addEventListener("click", async () => {
      try {
        if (typeof obterUnidades === "function") await obterUnidades();
        if (typeof preencherSelectUnidades === "function") {
          preencherSelectUnidades(document.getElementById("nova-unidade"), null);
        }
      } catch (erro) {
        // sem unidades agora; o botão de criar valida de qualquer forma
      }
    });
  });

  // Ao abrir a tela de Usuários pelo menu, sempre começa na lista
  const btnUsuarios = document.getElementById("btn-usuarios-admin");
  if (btnUsuarios) {
    btnUsuarios.addEventListener("click", () => alternarAba("lista"));
  }

  // Ao criar um usuário com sucesso, volta para a lista automaticamente.
  // Intercepta a resposta do POST /admin/usuarios, sem alterar o app.js.
  const fetchOriginal = window.fetch;
  window.fetch = async function (url, opcoes) {
    const resposta = await fetchOriginal.apply(this, arguments);
    try {
      const caminho = typeof url === "string" ? url : (url && url.url) || "";
      const metodo = ((opcoes && opcoes.method) || "GET").toUpperCase();
      const ehCriacao =
        caminho.indexOf("/admin/usuarios") !== -1 &&
        caminho.indexOf("/admin/usuarios/") === -1;
      if (ehCriacao && metodo === "POST" && resposta.ok) alternarAba("lista");
    } catch (erro) {
      // nunca atrapalha o fluxo original
    }
    return resposta;
  };
})();