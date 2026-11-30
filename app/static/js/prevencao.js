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

// Guarda: sem token, volta para o login.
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
    // Admin volta para o painel dele; usuário comum, para a tela de chamados.
    const ehAdmin = localStorage.getItem("isAdmin") === "1";
    window.location.href = ehAdmin
      ? "/static/admin.html"
      : "/static/chamados.html";
  });
}

const btnAtualizarPrevencao = document.getElementById("btn-atualizar-prevencao");
if (btnAtualizarPrevencao) {
  btnAtualizarPrevencao.addEventListener("click", carregarMensagens);
}

// ---- Captura de foto: câmera nativa ou galeria ----
// O input com capture="environment" abre a câmera traseira do celular
// direto pelo sistema. A foto tirada ali é entregue apenas ao formulário:
// o navegador não salva uma cópia na galeria do aparelho.
const campoCamera = document.getElementById("foto-camera");
const campoGaleria = document.getElementById("foto-galeria");
const previewFoto = document.getElementById("preview-foto");
let fotoSelecionada = null; // arquivo escolhido (da câmera ou da galeria)
let urlPreview = null; // URL do blob de pré-visualização, para liberar da memória

function limparFoto() {
  fotoSelecionada = null;
  if (urlPreview) {
    URL.revokeObjectURL(urlPreview);
    urlPreview = null;
  }
  if (previewFoto) {
    previewFoto.classList.add("oculto");
    previewFoto.removeAttribute("src");
  }
}

function mostrarPreview(arquivo) {
  if (!previewFoto) return;
  if (urlPreview) URL.revokeObjectURL(urlPreview);
  urlPreview = URL.createObjectURL(arquivo);
  previewFoto.src = urlPreview;
  previewFoto.classList.remove("oculto");
}

if (campoCamera) {
  campoCamera.addEventListener("change", () => {
    if (!campoCamera.files.length) return;
    fotoSelecionada = campoCamera.files[0];
    if (campoGaleria) campoGaleria.value = "";
    mostrarPreview(fotoSelecionada);
  });
}

if (campoGaleria) {
  campoGaleria.addEventListener("change", () => {
    if (!campoGaleria.files.length) return;
    fotoSelecionada = campoGaleria.files[0];
    if (campoCamera) campoCamera.value = "";
    mostrarPreview(fotoSelecionada);
  });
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

// ---- Visualização ampliada (lightbox) ----
// A lista mostra a foto em miniatura; ao tocar, a MESMA imagem já
// baixada (blob) abre em tela cheia, sem nova requisição. Tocar
// fora da foto (no fundo escuro) fecha.
let overlayFoto = null;

function abrirFotoAmpliada(urlFoto, autor) {
  if (!urlFoto) return;
  if (!overlayFoto) {
    overlayFoto = document.createElement("div");
    overlayFoto.id = "overlay-foto";
    overlayFoto.addEventListener("click", fecharFotoAmpliada);
    document.body.appendChild(overlayFoto);
  }
  overlayFoto.textContent = "";
  const img = document.createElement("img");
  img.src = urlFoto;
  img.alt = "Foto publicada" + (autor ? " por " + autor : "");
  overlayFoto.appendChild(img);
  overlayFoto.classList.add("aberto");
}

function fecharFotoAmpliada() {
  if (overlayFoto) overlayFoto.classList.remove("aberto");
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
      img.className = "foto-miniatura";
      img.alt = "Foto publicada por " + m.usuario_nome;
      img.addEventListener("click", () => abrirFotoAmpliada(img.src, m.usuario_nome));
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
    const campoDescricao = document.getElementById("descricao-foto");
    if (!fotoSelecionada) {
      mostrarMsgPrevencao(
        "Tire uma foto ou escolha uma da galeria antes de publicar.",
        "erro"
      );
      return;
    }
    const dados = new FormData();
    dados.append("descricao", campoDescricao.value.trim());
    dados.append("foto", fotoSelecionada);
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
      limparFoto();
      carregarMensagens();
    } catch (erro) {
      mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
    }
  });
}