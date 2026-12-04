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

// Gerente de Loja: só ajusta a tela (somente leitura). A autorização REAL
// é do servidor, que recusa publicar, confirmar recebimento e observar.
function ehGerentePrevencao() {
  return (
    localStorage.getItem("isGerente") === "1" &&
    localStorage.getItem("isAdmin") !== "1"
  );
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
  localStorage.removeItem("isGerente");
  localStorage.removeItem("unidadeId");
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
    // Admin volta para o painel dele; demais perfis, para a tela de chamados.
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

// ---- Abas: Criar mensagem / Mensagens publicadas ----
// Só uma aba visível por vez; trocar para "Mensagens publicadas"
// recarrega a lista automaticamente. Ao publicar, o sistema leva
// o usuário direto para o feed.
const botoesAba = document.querySelectorAll(".aba-prevencao");
const secoesAba = {
  criar: document.getElementById("aba-criar"),
  mensagens: document.getElementById("aba-mensagens"),
};

function alternarAba(nome) {
  botoesAba.forEach((botao) => {
    const ativo = botao.dataset.aba === nome;
    botao.classList.toggle("ativa", ativo);
    botao.setAttribute("aria-selected", ativo ? "true" : "false");
  });
  for (const chave in secoesAba) {
    if (secoesAba[chave]) {
      secoesAba[chave].classList.toggle("ativa", chave === nome);
    }
  }
  if (nome === "mensagens") carregarMensagens();
}

botoesAba.forEach((botao) => {
  botao.addEventListener("click", () => alternarAba(botao.dataset.aba));
});

// Gerente de Loja só consulta: some a aba "Criar mensagem" e a tela
// já abre direto no feed da loja.
if (ehGerentePrevencao()) {
  botoesAba.forEach((botao) => {
    if (botao.dataset.aba === "criar") botao.style.display = "none";
  });
  if (secoesAba.criar) {
    secoesAba.criar.classList.remove("ativa");
    secoesAba.criar.style.display = "none";
  }
  alternarAba("mensagens");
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

// ---- Movimentação entre unidades: checkbox + unidade de destino ----
// A origem é a unidade do perfil do colaborador (o servidor preenche);
// o destino é escolhido aqui e validado no servidor.
const checkboxMovimentacao = document.getElementById("checkbox-movimentacao");
const campoDestino = document.getElementById("campo-destino");
const selectDestino = document.getElementById("unidade-destino");
let unidadesCarregadas = false;

async function carregarUnidades() {
  if (!selectDestino || unidadesCarregadas) return;
  try {
    const resposta = await fetch("/unidades", {
      headers: cabecalhoAuthPrevencao(),
    });
    if (resposta.status === 401) {
      window.location.href = "/static/index.html";
      return;
    }
    if (!resposta.ok) {
      mostrarMsgPrevencao("Não foi possível carregar as unidades.", "erro");
      return;
    }
    const unidades = await resposta.json();
    selectDestino.textContent = "";
    const opcaoVazia = document.createElement("option");
    opcaoVazia.value = "";
    opcaoVazia.textContent = "Selecione a unidade de destino...";
    selectDestino.appendChild(opcaoVazia);
    for (const unidade of unidades) {
      const opcao = document.createElement("option");
      opcao.value = String(unidade.id);
      opcao.textContent = unidade.nome;
      selectDestino.appendChild(opcao);
    }
    unidadesCarregadas = true;
  } catch (erro) {
    mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
  }
}

if (checkboxMovimentacao) {
  checkboxMovimentacao.addEventListener("change", () => {
    if (!campoDestino) return;
    if (checkboxMovimentacao.checked) {
      campoDestino.classList.remove("oculto");
      carregarUnidades();
    } else {
      campoDestino.classList.add("oculto");
      if (selectDestino) selectDestino.value = "";
    }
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

// ---- Confirmação de recebimento (unidade de destino) ----
// O botão aparece para quem não é admin nem gerente; a autorização REAL
// é do servidor: só o perfil Prevenção da unidade de destino consegue
// confirmar — os demais recebem 403 com a mensagem do backend.
function criarBotaoConfirmar(m) {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "btn-confirmar-recebimento";
  botao.textContent = "Confirmar recebimento";
  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      const resposta = await fetch(
        "/prevencao/mensagens/" + m.id + "/receber",
        {
          method: "POST",
          headers: cabecalhoAuthPrevencao(),
        }
      );
      if (resposta.status === 401) {
        window.location.href = "/static/index.html";
        return;
      }
      if (!resposta.ok) {
        const erro = await resposta.json().catch(() => ({}));
        mostrarMsgPrevencao(
          erro.detail || "Não foi possível confirmar o recebimento.",
          "erro"
        );
        botao.disabled = false;
        return;
      }
      mostrarMsgPrevencao("Recebimento confirmado!", "ok");
      carregarMensagens();
    } catch (erro) {
      mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
      botao.disabled = false;
    }
  });
  return botao;
}

// ---- Observação do recebimento ----
// Aparece abaixo do status verde "Recebida". Editável só para a
// unidade de destino (m.pode_observar vem do servidor, que também
// valida o POST); para os demais, é somente leitura.
function criarCaixaObservacao(m) {
  const bloco = document.createElement("div");
  bloco.className = "observacao-recebimento";

  const titulo = document.createElement("label");
  titulo.className = "observacao-titulo";
  titulo.textContent = "Observação do recebimento";
  bloco.appendChild(titulo);

  const campo = document.createElement("textarea");
  campo.className = "observacao-campo";
  campo.maxLength = 1000;
  campo.rows = 3;
  campo.placeholder = "Escreva uma observação sobre o recebimento...";
  campo.value = m.recebimento_observacao || "";
  titulo.htmlFor = "observacao-" + m.id;
  campo.id = "observacao-" + m.id;
  bloco.appendChild(campo);

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "btn-salvar-observacao";
  botao.textContent = m.recebimento_observacao
    ? "Atualizar observação"
    : "Salvar observação";
  bloco.appendChild(botao);

  const aviso = document.createElement("p");
  aviso.className = "observacao-aviso";
  bloco.appendChild(aviso);

  botao.addEventListener("click", async () => {
    const texto = campo.value.trim();
    if (!texto) {
      aviso.textContent = "Escreva a observação antes de salvar.";
      aviso.className = "observacao-aviso erro";
      return;
    }
    botao.disabled = true;
    aviso.textContent = "Salvando...";
    aviso.className = "observacao-aviso";
    try {
      const resposta = await fetch(
        "/prevencao/mensagens/" + m.id + "/observacao",
        {
          method: "POST",
          headers: Object.assign(
            { "Content-Type": "application/json" },
            cabecalhoAuthPrevencao()
          ),
          body: JSON.stringify({ observacao: texto }),
        }
      );
      if (resposta.status === 401) {
        window.location.href = "/static/index.html";
        return;
      }
      if (!resposta.ok) {
        const erro = await resposta.json().catch(() => ({}));
        let detalhe = erro.detail;
        if (Array.isArray(detalhe)) detalhe = "Observação inválida.";
        aviso.textContent = detalhe || "Não foi possível salvar a observação.";
        aviso.className = "observacao-aviso erro";
        botao.disabled = false;
        return;
      }
      aviso.textContent = "Observação salva!";
      aviso.className = "observacao-aviso ok";
      botao.textContent = "Atualizar observação";
      botao.disabled = false;
    } catch (erro) {
      aviso.textContent = "Falha de conexão com o servidor.";
      aviso.className = "observacao-aviso erro";
      botao.disabled = false;
    }
  });

  return bloco;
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
    const ehGerente = ehGerentePrevencao();
    const unidadeDoUsuario = Number(localStorage.getItem("unidadeId")) || null;
    if (!mensagens.length) {
      const p = document.createElement("p");
      p.textContent = ehGerente
        ? "Nenhuma movimentação da sua loja ainda."
        : "Nenhuma publicação ainda.";
      lista.appendChild(p);
      return;
    }
    const ehAdmin = localStorage.getItem("isAdmin") === "1";
    for (const m of mensagens) {
      const div = document.createElement("div");
      div.className = "publicacao";

      const meta = document.createElement("p");
      meta.className = "meta";
      meta.textContent =
        m.usuario_nome + " · " + new Date(m.criado_em).toLocaleString("pt-BR");
      div.appendChild(meta);

      if (m.solicitante_nome) {
        const solicitante = document.createElement("p");
        solicitante.className = "meta";
        solicitante.textContent = "Solicitante: " + m.solicitante_nome;
        div.appendChild(solicitante);
      }

      const ehMovimentacao =
        m.unidade_origem_id != null && m.unidade_destino_id != null;
      if (ehMovimentacao) {
        const rota = document.createElement("p");
        rota.className = "movimentacao-rota";
        let prefixoSentido = "";
        if (ehGerente && unidadeDoUsuario) {
          if (m.unidade_origem_id === unidadeDoUsuario) prefixoSentido = "Saída — ";
          else if (m.unidade_destino_id === unidadeDoUsuario) prefixoSentido = "Entrada — ";
        }
        rota.textContent =
          prefixoSentido +
          "De: " + (m.unidade_origem_nome || "?") +
          " → Para: " + (m.unidade_destino_nome || "?");
        div.appendChild(rota);
      }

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

      if (ehMovimentacao) {
        const status = document.createElement("p");
        status.className =
          "movimentacao-status " + (m.recebida ? "recebida" : "aguardando");
        if (m.recebida) {
          let texto =
            "Recebida em " + new Date(m.recebida_em).toLocaleString("pt-BR");
          if (m.recebida_por_nome) texto += " por " + m.recebida_por_nome;
          status.textContent = texto;
        } else {
          status.textContent = "Aguardando recebimento";
        }
        div.appendChild(status);

        // Observação: editável para a unidade de destino, leitura para os demais.
        if (m.recebida) {
          if (m.pode_observar) {
            div.appendChild(criarCaixaObservacao(m));
          } else if (m.recebimento_observacao) {
            const bloco = document.createElement("div");
            bloco.className = "observacao-recebimento somente-leitura";
            const rotulo = document.createElement("p");
            rotulo.className = "observacao-titulo";
            rotulo.textContent = "Observação do recebimento";
            const texto = document.createElement("p");
            texto.className = "observacao-texto";
            texto.textContent = m.recebimento_observacao;
            bloco.appendChild(rotulo);
            bloco.appendChild(texto);
            div.appendChild(bloco);
          }
        }

        if (!m.recebida && !ehAdmin && !ehGerente) {
          div.appendChild(criarBotaoConfirmar(m));
        }
      }

      lista.appendChild(div);
    }
  } catch (erro) {
    mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
  }
}

// Gerente já carregou o feed ao abrir a aba "mensagens" (acima).
if (!ehGerentePrevencao()) {
  carregarMensagens();
}

const formPrevencao = document.getElementById("form-prevencao");

// ---- Campo obrigatório "Seu nome" no formulário de publicação ----
// Quem está fazendo a solicitação; não precisa ser o dono do login.
// O campo é criado aqui (sem mexer no HTML) e a validação final é do backend.
if (formPrevencao && !document.getElementById("seu-nome")) {
  const textareaDescricao = document.getElementById("descricao-foto");
  if (textareaDescricao) {
    const rotuloSeuNome = document.createElement("label");
    rotuloSeuNome.htmlFor = "seu-nome";
    rotuloSeuNome.textContent = "Seu nome";
    const campoSeuNome = document.createElement("input");
    campoSeuNome.id = "seu-nome";
    campoSeuNome.type = "text";
    campoSeuNome.maxLength = 150;
    campoSeuNome.required = true;
    campoSeuNome.autocomplete = "name";
    campoSeuNome.placeholder = "Nome de quem está solicitando";

    const rotuloDescricao = formPrevencao.querySelector('label[for="descricao-foto"]');
    const referencia = rotuloDescricao || textareaDescricao;
    referencia.parentNode.insertBefore(rotuloSeuNome, referencia);
    referencia.parentNode.insertBefore(campoSeuNome, referencia);
  }
}

if (formPrevencao) {
  formPrevencao.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const campoDescricao = document.getElementById("descricao-foto");

    const campoNome = document.getElementById("seu-nome");
    const solicitanteNome = campoNome
      ? campoNome.value.trim().replace(/\s+/g, " ")
      : "";
    if (!solicitanteNome) {
      mostrarMsgPrevencao('Informe o campo "Seu nome".', "erro");
      if (campoNome) campoNome.focus();
      return;
    }

    if (!fotoSelecionada) {
      mostrarMsgPrevencao(
        "Tire uma foto ou escolha uma da galeria antes de publicar.",
        "erro"
      );
      return;
    }

    const ehMovimentacao = !!(checkboxMovimentacao && checkboxMovimentacao.checked);
    if (ehMovimentacao && (!selectDestino || !selectDestino.value)) {
      mostrarMsgPrevencao(
        "Escolha a unidade de destino da movimentação.",
        "erro"
      );
      return;
    }

    const dados = new FormData();
    dados.append("solicitante_nome", solicitanteNome);
    dados.append("descricao", campoDescricao.value.trim());
    dados.append("foto", fotoSelecionada);
    dados.append("eh_movimentacao", ehMovimentacao ? "true" : "false");
    if (ehMovimentacao) {
      dados.append("unidade_destino_id", selectDestino.value);
    }

    mostrarMsgPrevencao("Enviando...", "");
    try {
      const resposta = await fetch("/prevencao/mensagens", {
        method: "POST",
        headers: cabecalhoAuthPrevencao(),
        body: dados,
      });
      if (!resposta.ok) {
        const erro = await resposta.json().catch(() => ({}));
        const detalhe =
          typeof erro.detail === "string"
            ? erro.detail
            : "Não foi possível publicar.";
        mostrarMsgPrevencao(detalhe, "erro");
        return;
      }
      mostrarMsgPrevencao("Publicação enviada!", "ok");
      formPrevencao.reset();
      if (campoDestino) campoDestino.classList.add("oculto");
      if (selectDestino) selectDestino.value = "";
      limparFoto();
      // Leva o usuário para o feed, já recarregando a lista.
      alternarAba("mensagens");
    } catch (erro) {
      mostrarMsgPrevencao("Falha de conexão com o servidor.", "erro");
    }
  });
}