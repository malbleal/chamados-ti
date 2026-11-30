"use strict";
// ---- Chat de Prevenção ----
// As fotos NUNCA são pedidas por URL direta: o JavaScript busca cada
// imagem com o token no cabeçalho e cria um blob local. Quem não tem
// permissão recebe 403 do servidor, mesmo montando o link na mão.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/static/sw.js");
}

function cabecalhoAuthPrevencao() {
  return { Authorization: "Bearer " + localStorage.getItem("token") };
}

function mostrarMsgPrevencao(texto, tipo) {
  const p = document.getElementById("msg-prevencao");
  if (!p) return;
  p.textContent = texto;
  p.className = "msg " + (tipo || "");
}

function sairPrevencao() {
  localStorage.removeItem("token");
  localStorage.removeItem("isAdmin");
  localStorage.removeItem("isPrevencao");
  localStorage.removeItem("matricula");
  window.location.href = "/static/index.html";
}

// Guarda: sem token, ou sem permissão, volta para o login/chamados.
if (!localStorage.getItem("token")) {
  window.location.href = "/static/index.html";
}

const btnSairPrevencao = document.getElementById("btn-sair-prevencao");
if (btnSairPrevencao) {
  btnSairPrevencao.addEventListener("click", sairPrevencao);
}

const btnVoltarChamados = document.getElementById("btn-voltar-chamados");
if (btnVoltarChamados) {
  btnVoltarChamados.addEventListener("click", () => {
    window.location.href = "/static/chamados.html";
  });
}

const btnAtualizarPrevencao = document.getElementById("btn-atualizar-prevencao");
if (btnAtualizarPrevencao) {
  btnAtualizarPrevencao.addEventListener("click", carregarMensagens);
}

async function carregarFoto(nomeArquivo, img) {
  try {
    const resposta = await fetch(
      "/prevencao/fotos/" + encodeURIComponent(nomeArquivo),
      { headers: cabecalhoAuthPrevencao() }
    );
    if (!resposta.ok) {
      img.alt = "Foto indisponível.";
      return;
    }
    const blob = await resposta.blob();
    img.src = URL.createObjectURL(blob);
  } catch (erro) {
    img.alt = "Foto indisponível.";
  }
}

async function carregarMensagens() {
  const lista = document.getElementById("lista-prevencao");
  if (!lista) return;
  try {
    const resposta = await fetch("/prevencao/mensagens", {
      headers: cabecalhoAuthPrevencao(),
    });
    if (resposta.status === 401) {
      window.location.href = "/static/index.html";
      return;
    }
    if (resposta.status === 403) {
      window.location.href = "/static/chamados.html";
      return;
    }
    if (!resposta.ok) {
      mostrarMsgPrevencao("Erro ao carregar mensagens.", "erro");
      return;
    }
    const mensagens = await resposta.json();
    lista.textContent = "";
    if (!mensagens.length) {
      const p = document.createElement("p");
      p.textContent = "Nenhuma publicação ainda.";
      lista.appendChild(p);
      return;
    }
    for (const m of mensagens) {
      const div = document.createElement("div");
      div.className = "publicacao";

      const meta = document.createElement("p");
      meta.className = "meta";
      meta.textContent =
        m.usuario_nome + " · " + new Date(m.criado_em).toLocaleString("pt-BR");
      div.appendChild(meta);

      const img = document.createElement("img");
      img.alt = "Foto publicada por " + m.usuario_nome;
      div.appendChild(img);
      carregarFoto(m.foto_arquivo, img);

      const desc = document.createElement("p");
      desc.className = "descricao";
      desc.textContent = m.descricao;
      div.appendChild(desc);

      lista.appendChild(div);
    }
  } catch (erro) {
    mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
  }
}
carregarMensagens();

const formPrevencao = document.getElementById("form-prevencao");
if (formPrevencao) {
  formPrevencao.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const campoFoto = document.getElementById("foto");
    const campoDescricao = document.getElementById("descricao-foto");
    if (!campoFoto.files.length) {
      mostrarMsgPrevencao("Escolha uma foto.", "erro");
      return;
    }
    const dados = new FormData();
    dados.append("descricao", campoDescricao.value.trim());
    dados.append("foto", campoFoto.files[0]);
    mostrarMsgPrevencao("Enviando...", "");
    try {
      const resposta = await fetch("/prevencao/mensagens", {
        method: "POST",
        headers: cabecalhoAuthPrevencao(),
        body: dados,
      });
      if (!resposta.ok) {
        const erro = await resposta.json().catch(() => ({}));
        mostrarMsgPrevencao(erro.detail || "Não foi possível publicar.", "erro");
        return;
      }
      mostrarMsgPrevencao("Publicação enviada!", "ok");
      formPrevencao.reset();
      carregarMensagens();
    } catch (erro) {
      mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
    }
  });
}