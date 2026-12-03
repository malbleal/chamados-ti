"use strict";
// ---- Configurações > Acesso por IP (somente admin) ----
// Arquivo autocontido: não altera o app.js. Se integra à navegação
// existente embrulhando mostrarSecao(), para esta seção esconder
// quando qualquer outra tela for aberta.
(function () {
  const secao = document.getElementById("secao-config-admin");
  const botaoMenu = document.getElementById("btn-config-admin");
  if (!secao || !botaoMenu) return;

  if (typeof window.mostrarSecao === "function") {
    const original = window.mostrarSecao;
    window.mostrarSecao = function (alvo) {
      original(alvo);
      if (alvo !== secao) secao.classList.add("oculto");
    };
  }

  const msg = document.getElementById("msg-config");

  function mostrar(texto, tipo) {
    msg.textContent = texto || "";
    msg.className = "msg " + (tipo || "");
  }

  function el(tag, texto, classe) {
    const e = document.createElement(tag);
    if (texto != null) e.textContent = texto;
    if (classe) e.className = classe;
    return e;
  }

  function botao(texto, aoClicar) {
    const b = el("button", texto);
    b.type = "button";
    b.addEventListener("click", aoClicar);
    return b;
  }

  function dataHora(valor) {
    return valor ? new Date(valor).toLocaleString("pt-BR") : "—";
  }

  async function chamar(metodo, caminho, corpo) {
    const opcoes = { method: metodo, headers: cabecalhoAuth() };
    if (corpo !== undefined) opcoes.body = JSON.stringify(corpo);
    const resposta = await fetch("/admin/acesso-ip" + caminho, opcoes);
    const dados = await resposta.json().catch(() => ({}));
    if (resposta.status === 401) {
      window.location.href = "/static/index.html";
      throw new Error("Sessão expirada.");
    }
    if (!resposta.ok) {
      throw new Error(
        typeof dados.detail === "string"
          ? dados.detail
          : "Não foi possível concluir a ação."
      );
    }
    return dados;
  }

  async function executar(acao, sucessoPadrao) {
    try {
      const dados = await acao();
      mostrar(dados && dados.mensagem ? dados.mensagem : sucessoPadrao, "ok");
    } catch (erro) {
      mostrar(erro.message || "Falha de conexão com o servidor.", "erro");
    }
    await carregar();
  }

  function renderizarEstado(d) {
    const box = document.getElementById("config-estado");
    box.textContent = "";
    box.appendChild(el("h3", "Restrição por IP: " + (d.ativo ? "LIGADA" : "DESLIGADA")));
    box.appendChild(
      el("span", d.ativo ? "ligada" : "desligada", "selo " + (d.ativo ? "aberto" : "resolvido"))
    );
    box.appendChild(
      el(
        "p",
        "Seu IP visto pelo servidor: " + d.meu_ip +
          (d.meu_ip_liberado ? " (liberado)" : " (NÃO liberado)"),
        "meta"
      )
    );
    const acoes = el("p", null, "meta acoes-unidade");
    acoes.appendChild(
      botao(d.ativo ? "Desligar restrição" : "Ligar restrição", () => {
        const pergunta = d.ativo
          ? "Desligar a restrição? Qualquer IP que alcance o servidor poderá abrir o sistema (o login continua exigido)."
          : "Ligar a restrição? Só os IPs/faixas ativos da lista poderão abrir o sistema.";
        if (!confirm(pergunta)) return;
        executar(() => chamar("PUT", "/estado", { ativo: !d.ativo }), "Estado atualizado.");
      })
    );
    box.appendChild(acoes);
  }

  function renderizarIps(ips) {
    const lista = document.getElementById("lista-ips");
    lista.textContent = "";
    if (!ips.length) {
      lista.appendChild(el("p", "Nenhum IP ou faixa cadastrado ainda."));
      return;
    }
    for (const i of ips) {
      const div = el("div", null, "chamado");
      div.appendChild(el("h3", i.valor));
      div.appendChild(
        el("span", i.ativo ? "ativo" : "inativo", "selo " + (i.ativo ? "aberto" : "resolvido"))
      );
      div.appendChild(
        el(
          "p",
          i.descricao + " · cadastrado por " + (i.criado_por_nome || "—") +
            " em " + dataHora(i.criado_em),
          "meta"
        )
      );
      const acoes = el("p", null, "meta acoes-unidade");
      acoes.appendChild(
        botao(i.ativo ? "Desativar" : "Ativar", () =>
          executar(() => chamar("PUT", "/ips/" + i.id, { ativo: !i.ativo }), "IP atualizado.")
        )
      );
      acoes.appendChild(
        botao("Remover", () => {
          if (!confirm("Remover " + i.valor + " da lista?")) return;
          executar(() => chamar("DELETE", "/ips/" + i.id), "IP removido.");
        })
      );
      div.appendChild(acoes);
      lista.appendChild(div);
    }
  }

  function renderizarBloqueados(bloqueados) {
    const lista = document.getElementById("lista-bloqueados");
    lista.textContent = "";
    if (!bloqueados.length) {
      lista.appendChild(el("p", "Nenhum acesso bloqueado desde que o servidor foi iniciado."));
      return;
    }
    for (const b of bloqueados) {
      const div = el("div", null, "chamado");
      div.appendChild(el("h3", b.ip));
      div.appendChild(
        el(
          "p",
          b.tentativas + " requisição(ões) bloqueada(s) · última em " + dataHora(b.ultima_vez),
          "meta"
        )
      );
      const acoes = el("p", null, "meta acoes-unidade");
      acoes.appendChild(
        botao("Liberar este IP", () => {
          const descricao = prompt("Descrição para " + b.ip + " (ex.: Loja Centro):");
          if (!descricao || !descricao.trim()) return;
          executar(
            () => chamar("POST", "/ips", { valor: b.ip, descricao: descricao.trim() }),
            "IP liberado."
          );
        })
      );
      div.appendChild(acoes);
      lista.appendChild(div);
    }
  }

  async function carregar() {
    try {
      const dados = await chamar("GET", "");
      renderizarEstado(dados);
      renderizarIps(dados.ips);
      renderizarBloqueados(dados.bloqueados);
    } catch (erro) {
      mostrar(erro.message || "Falha ao carregar as configurações.", "erro");
    }
  }

  botaoMenu.addEventListener("click", () => {
    window.mostrarSecao(secao);
    mostrar("");
    carregar();
  });

  const botaoAtualizar = document.getElementById("btn-atualizar-config");
  if (botaoAtualizar) {
    botaoAtualizar.addEventListener("click", () => {
      mostrar("");
      carregar();
    });
  }

  const form = document.getElementById("form-novo-ip");
  if (form) {
    form.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const valor = document.getElementById("ip-valor").value.trim();
      const descricao = document.getElementById("ip-descricao").value.trim();
      await executar(() => chamar("POST", "/ips", { valor, descricao }), "IP liberado.");
      if (msg.classList.contains("ok")) form.reset();
    });
  }
})();