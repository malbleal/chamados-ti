"use strict";

// ---- Service worker (PWA) ----
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/static/sw.js");
}

// ---- Utilidades ----
function salvarSessao(resposta, matricula) {
  localStorage.setItem("token", resposta.access_token);
  localStorage.setItem("isAdmin", resposta.is_admin ? "1" : "0");
  localStorage.setItem("isPrevencao", resposta.is_prevencao ? "1" : "0");
  localStorage.setItem("isGerente", resposta.is_gerente ? "1" : "0");
  localStorage.setItem(
    "unidadeId",
    resposta.unidade_id != null ? String(resposta.unidade_id) : ""
  );
  // Guardamos a matricula para a regra "a senha nao pode conter a matricula"
  if (matricula) localStorage.setItem("matricula", matricula);
}

function esquecerSessao() {
  localStorage.removeItem("token");
  localStorage.removeItem("isAdmin");
  localStorage.removeItem("isPrevencao");
  localStorage.removeItem("isGerente");
  localStorage.removeItem("unidadeId");
  localStorage.removeItem("matricula");
}

// Gerente de Loja: só ajusta a tela (somente leitura). A autorização REAL
// é sempre do servidor — o backend recusa qualquer escrita que não seja
// abrir chamado da própria loja.
function ehGerente() {
  return (
    localStorage.getItem("isGerente") === "1" &&
    localStorage.getItem("isAdmin") !== "1"
  );
}

function mostrarMsg(texto, tipo) {
  const p = document.getElementById("msg");
  if (!p) return;
  p.textContent = texto;
  p.className = "msg " + (tipo || "");
}

function esc(texto) {
  return String(texto)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Erros 422 do FastAPI chegam como lista; só texto simples vai para a tela.
function textoErro(dados, padrao) {
  const detalhe = dados && dados.detail;
  if (typeof detalhe === "string" && detalhe) return detalhe;
  if (Array.isArray(detalhe) && detalhe.length) {
    return "Verifique os campos obrigatórios e tente novamente.";
  }
  return padrao;
}

function cabecalhoAuth() {
  return {
    "Content-Type": "application/json",
    Authorization: "Bearer " + localStorage.getItem("token"),
  };
}

// ---- Tipos de usuário (nomes exibidos em cadastro, edição e listagem) ----
// "comum" = Fiscal de Loja. Os valores enviados à API continuam os mesmos.
const TIPOS_USUARIO = [
  { valor: "comum", texto: "Fiscal de Loja" },
  { valor: "gerente", texto: "Gerente de Loja" },
  { valor: "prevencao", texto: "Prevenção" },
  { valor: "admin", texto: "Administrador (Equipe de TI)" },
];

function preencherSelectTipos(select, selecionado) {
  if (!select) return;
  select.textContent = "";
  for (const tipo of TIPOS_USUARIO) {
    const opcao = document.createElement("option");
    opcao.value = tipo.valor;
    opcao.textContent = tipo.texto;
    if (tipo.valor === selecionado) opcao.selected = true;
    select.appendChild(opcao);
  }
}

// Select de tipo do formulário "Novo usuário" (admin)
preencherSelectTipos(document.getElementById("nova-tipo"), "comum");

// ---- Estado global do chat aberto (uma tela por página) ----
let chamadoAbertoId = null; // tela do usuário
let chamadoAdminId = null; // painel do admin
let chatAssinatura = ""; // conteúdo atual do chat, para só re-renderizar se mudar

// ---- Navegação centralizada: mostra UMA seção e esconde todas as outras ----
function mostrarSecao(secaoAlvo) {
  const secoes = document.querySelectorAll(
    "main.lista, #secao-historico, #secao-detalhe, " +
      "#secao-historico-admin, #secao-unidades-admin, " +
      "#secao-usuarios-admin, #secao-detalhe-admin"
  );
  for (const secao of secoes) secao.classList.add("oculto");
  if (secaoAlvo) secaoAlvo.classList.remove("oculto");
  window.scrollTo(0, 0);
}

function irParaPrincipal() {
  mostrarSecao(document.querySelector("main.lista"));
  chamadoAbertoId = null;
  chamadoAdminId = null;
  chatAssinatura = "";
}

// ---- Renderização do chat (compartilhada entre as duas telas) ----
function renderizarMensagensEm(containerId, mensagens) {
  const divMsgs = document.getElementById(containerId);
  if (!divMsgs) return;
  divMsgs.textContent = "";
  if (!mensagens.length) {
    const p = document.createElement("p");
    p.textContent = "Sem mensagens ainda.";
    divMsgs.appendChild(p);
    return;
  }
  for (const m of mensagens) {
    const div = document.createElement("div");
    div.className = "mensagem";
    const autor = document.createElement("strong");
    autor.textContent = m.autor_nome || "Usuário " + m.autor_id;
    div.appendChild(autor);
    div.appendChild(document.createTextNode(" — " + m.mensagem));
    divMsgs.appendChild(div);
  }
}

function renderizarEventosEm(containerId, eventos) {
  const divEv = document.getElementById(containerId);
  if (!divEv) return;
  divEv.textContent = "";
  for (const e of eventos) {
    const div = document.createElement("div");
    div.className = "evento";
    div.textContent =
      (e.evento ?? e.tipo ?? "") + " · " +
      new Date(e.criado_em).toLocaleString("pt-BR");
    divEv.appendChild(div);
  }
}

// ---- Bloqueio de mensagens em chamados resolvidos ----
// Esconde o formulário de mensagem e mostra o aviso quando o chamado
// está "resolvido"; faz o contrário quando ele é reaberto.
// Gerente de Loja nunca escreve no chat: o formulário fica sempre oculto
// e aparece um aviso de somente leitura no lugar.
function aplicarBloqueioResolvido(status, formId, avisoId) {
  const resolvido = status === "resolvido";
  const somenteLeitura = ehGerente();
  const form = document.getElementById(formId);
  if (form) form.classList.toggle("oculto", resolvido || somenteLeitura);
  const aviso = document.getElementById(avisoId);
  if (aviso) aviso.classList.toggle("oculto", !resolvido || somenteLeitura);

  if (somenteLeitura && form) {
    let avisoLeitura = document.getElementById("aviso-somente-leitura");
    if (!avisoLeitura) {
      avisoLeitura = document.createElement("p");
      avisoLeitura.id = "aviso-somente-leitura";
      avisoLeitura.className = "aviso-bloqueio";
      avisoLeitura.textContent =
        "Gerente de Loja: acesso somente leitura. " +
        "Para tratar deste chamado, fale com a equipe de TI.";
      form.insertAdjacentElement("afterend", avisoLeitura);
    }
  }
}

// ---- Atualização automática do chat aberto (a cada 5 segundos) ----
function contextoChatAtivo() {
  const contextos = [
    {
      secaoId: "secao-detalhe",
      msgsId: "detalhe-mensagens",
      eventosId: "detalhe-eventos",
      formId: "form-mensagem",
      avisoId: "aviso-resolvido",
      idAtual: () => chamadoAbertoId,
    },
    {
      secaoId: "secao-detalhe-admin",
      msgsId: "detalhe-mensagens-admin",
      eventosId: "detalhe-eventos-admin",
      formId: "form-mensagem-admin",
      avisoId: "aviso-resolvido-admin",
      idAtual: () => chamadoAdminId,
    },
  ];
  for (const ctx of contextos) {
    const secao = document.getElementById(ctx.secaoId);
    if (secao && !secao.classList.contains("oculto") && ctx.idAtual()) return ctx;
  }
  return null;
}

async function atualizarChatAberto() {
  const ctx = contextoChatAtivo();
  if (!ctx) return;
  try {
    const resposta = await fetch("/chamados/" + ctx.idAtual(), {
      headers: cabecalhoAuth(),
    });
    if (!resposta.ok) return;
    const dados = await resposta.json();
    const assinatura = JSON.stringify([
      dados.mensagens,
      dados.eventos,
      dados.chamado.status,
    ]);
    if (assinatura === chatAssinatura) return; // nada mudou; não pisca a tela
    chatAssinatura = assinatura;
    renderizarMensagensEm(ctx.msgsId, dados.mensagens);
    renderizarEventosEm(ctx.eventosId, dados.eventos);
    aplicarBloqueioResolvido(dados.chamado.status, ctx.formId, ctx.avisoId);
  } catch (erro) {
    // sem conexão agora; tenta de novo no próximo ciclo
  }
}
setInterval(atualizarChatAberto, 5000);

// ---- Política de senha (mesmas regras validadas no backend,
// em app/core/seguranca.py -> validar_nova_senha) ----
function temSequenciaDeDigitos(valor) {
  for (let i = 0; i < valor.length - 2; i++) {
    const a = valor.charCodeAt(i);
    const b = valor.charCodeAt(i + 1);
    const c = valor.charCodeAt(i + 2);
    const tresDigitos =
      /[0-9]/.test(valor[i]) &&
      /[0-9]/.test(valor[i + 1]) &&
      /[0-9]/.test(valor[i + 2]);
    if (
      tresDigitos &&
      ((b - a === 1 && c - b === 1) || (a - b === 1 && b - c === 1))
    ) {
      return true; // 123 (crescente) ou 987 (decrescente)
    }
  }
  return false;
}

function regrasDeSenha() {
  const matricula = (localStorage.getItem("matricula") || "").toLowerCase();
  return [
    { id: "regra-tamanho", ok: (v) => v.length >= 8 },
    {
      id: "regra-letra",
      ok: (v) => [...v].some((ch) => ch.toUpperCase() !== ch.toLowerCase()),
    },
    { id: "regra-sequencia", ok: (v) => !temSequenciaDeDigitos(v) },
    {
      id: "regra-matricula",
      ok: (v) => !matricula || !v.toLowerCase().includes(matricula),
    },
  ];
}

function senhaAtendeRegras(valor) {
  let todasOk = true;
  for (const regra of regrasDeSenha()) {
    const passou = regra.ok(valor);
    const item = document.getElementById(regra.id);
    if (item) item.classList.toggle("ok", passou);
    if (!passou) todasOk = false;
  }
  return todasOk;
}

// ---- Login ----
const formLogin = document.getElementById("form-login");
if (formLogin) {
  formLogin.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const matricula = document.getElementById("matricula").value.trim();
    const senha = document.getElementById("senha").value;
    mostrarMsg("Verificando...", "");
    try {
      const resposta = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ matricula, senha }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        mostrarMsg(dados.detail || "Não foi possível entrar.", "erro");
        return;
      }
      salvarSessao(dados, matricula);
      if (dados.must_change_password) {
        window.location.href = "/static/trocar-senha.html";
      } else {
        window.location.href = dados.is_admin
          ? "/static/admin.html"
          : "/static/chamados.html";
      }
    } catch (erro) {
      mostrarMsg("Falha de conexão com o servidor.", "erro");
    }
  });
}

// ---- Troca obrigatória de senha (com checklist das regras) ----
const formTroca = document.getElementById("form-troca-senha");
const campoNovaSenha = document.getElementById("nova-senha");
if (formTroca && campoNovaSenha) {
  if (!localStorage.getItem("token")) {
    window.location.href = "/static/index.html";
  }

  // Marca as regras ao vivo enquanto o usuário digita
  campoNovaSenha.addEventListener("input", () => {
    senhaAtendeRegras(campoNovaSenha.value);
  });
  senhaAtendeRegras(campoNovaSenha.value);

  formTroca.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const nova = campoNovaSenha.value;
    const confirma = document.getElementById("confirma-senha").value;
    if (!senhaAtendeRegras(nova)) {
      mostrarMsg("A senha não atende às regras destacadas acima.", "erro");
      return;
    }
    if (nova !== confirma) {
      mostrarMsg("As senhas não coincidem.", "erro");
      return;
    }
    try {
      const resposta = await fetch("/auth/trocar-senha", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + localStorage.getItem("token"),
        },
        body: JSON.stringify({ nova_senha: nova }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        mostrarMsg(dados.detail || "Não foi possível trocar a senha.", "erro");
        return;
      }
      esquecerSessao();
      mostrarMsg(dados.mensagem || "Senha alterada. Faça login novamente.", "ok");
      setTimeout(() => (window.location.href = "/static/index.html"), 2000);
    } catch (erro) {
      mostrarMsg("Falha de conexão com o servidor.", "erro");
    }
  });
}

// ---- Tela de chamados (lista, novo chamado, detalhe/chat) ----
const listaChamados = document.getElementById("lista-chamados");
if (listaChamados) {
  if (!localStorage.getItem("token")) {
    window.location.href = "/static/index.html";
  } else {
    // Gerente de Loja enxerga todos os chamados da loja dele
    if (ehGerente() && listaChamados.parentElement) {
      const tituloLista = listaChamados.parentElement.querySelector("h1");
      if (tituloLista) tituloLista.textContent = "Chamados da minha loja";
    }
    carregarMeusChamados();
    carregarUnidadesFormulario();
  }
}

const btnSair = document.getElementById("btn-sair");
if (btnSair) {
  btnSair.addEventListener("click", () => {
    esquecerSessao();
    window.location.href = "/static/index.html";
  });
}

const btnInicio = document.getElementById("btn-inicio");
if (btnInicio) {
  btnInicio.addEventListener("click", () => {
    irParaPrincipal();
    carregarMeusChamados();
  });
}

// ---- Campo obrigatório "Seu nome" no formulário de novo chamado ----
// Quem está fazendo a solicitação; não precisa ser o dono do login.
// O campo é criado aqui (sem mexer no HTML) e a validação final é do backend.
const formNovo = document.getElementById("form-novo-chamado");
if (formNovo && !document.getElementById("seu-nome")) {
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
  formNovo.insertBefore(rotuloSeuNome, formNovo.firstChild);
  formNovo.insertBefore(campoSeuNome, rotuloSeuNome.nextSibling);
}

if (formNovo) {
  formNovo.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const msgNovo = document.getElementById("msg-novo");

    const campoNome = document.getElementById("seu-nome");
    const solicitanteNome = campoNome
      ? campoNome.value.trim().replace(/\s+/g, " ")
      : "";
    if (!solicitanteNome) {
      msgNovo.textContent = 'Informe o campo "Seu nome".';
      msgNovo.className = "msg erro";
      if (campoNome) campoNome.focus();
      return;
    }

    msgNovo.textContent = "Enviando...";
    msgNovo.className = "msg";
    try {
      const resposta = await fetch("/chamados", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({
          solicitante_nome: solicitanteNome,
          titulo: document.getElementById("titulo").value.trim(),
          categoria: document.getElementById("categoria").value,
          unidade_id: Number(document.getElementById("unidade").value),
          descricao: document.getElementById("descricao").value.trim(),
        }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        msgNovo.textContent = textoErro(dados, "Não foi possível abrir o chamado.");
        msgNovo.className = "msg erro";
        return;
      }
      // O chamado existe; agora as fotos podem ser enviadas, porque o nome
      // dos arquivos no servidor depende do número do chamado (12.jpg...).
      formNovo.reset();
      const total = fotosChamadoSelecionadas.length;
      if (total) {
        let enviadas = 0;
        let erroFoto = null;
        for (let i = 0; i < total; i++) {
          msgNovo.textContent =
            "Chamado #" + dados.id + " aberto. Enviando foto " + (i + 1) +
            " de " + total + "...";
          msgNovo.className = "msg";
          try {
            await enviarFotoDoChamado(dados.id, fotosChamadoSelecionadas[i]);
            enviadas++;
          } catch (erroEnvio) {
            erroFoto = erroEnvio;
            break;
          }
        }
        if (erroFoto) {
          msgNovo.textContent =
            "Chamado #" + dados.id + " aberto, mas " +
            (enviadas === 0
              ? "nenhuma foto foi enviada"
              : "somente " + enviadas + " de " + total + " fotos foram enviadas") +
            ": " + erroFoto.message;
          msgNovo.className = "msg erro";
        } else {
          msgNovo.textContent =
            "Chamado #" + dados.id + " aberto com sucesso, com " + enviadas +
            (enviadas === 1 ? " foto anexada!" : " fotos anexadas!");
          msgNovo.className = "msg ok";
        }
      } else {
        msgNovo.textContent = "Chamado #" + dados.id + " aberto com sucesso!";
        msgNovo.className = "msg ok";
      }
      limparFotosChamado();
      carregarMeusChamados();
    } catch (erro) {
      msgNovo.textContent = "Falha de conexão com o servidor.";
      msgNovo.className = "msg erro";
    }
  });
}

// ---- Fotos em chamados: captura, upload e visualização ----
// Mesmo padrão da Prevenção: a foto NUNCA é pedida por URL direta;
// o JavaScript busca cada imagem com o token no cabeçalho e cria um
// blob local. Quem não tem permissão recebe 403 do servidor.
// O input com capture="environment" abre a câmera traseira do celular
// direto pelo sistema, sem salvar cópia na galeria do aparelho.
// Várias fotos são permitidas: câmera e galeria ACRESCENTAM arquivos
// à mesma lista, e cada miniatura da pré-visualização pode ser removida.
const campoCameraChamado = document.getElementById("foto-camera");
const campoGaleriaChamado = document.getElementById("foto-galeria");
const previewFotosChamado = document.getElementById("preview-fotos");

let fotosChamadoSelecionadas = []; // arquivos escolhidos, na ordem adicionada
let urlsPreviewChamado = []; // URL de blob para cada arquivo, mesma ordem
let urlsFotosAbertas = []; // blobs de miniaturas já renderizadas no detalhe

function limparFotosChamado() {
  fotosChamadoSelecionadas = [];
  for (const item of urlsPreviewChamado) URL.revokeObjectURL(item.url);
  urlsPreviewChamado = [];
  if (previewFotosChamado) previewFotosChamado.textContent = "";
  if (campoCameraChamado) campoCameraChamado.value = "";
  if (campoGaleriaChamado) campoGaleriaChamado.value = "";
}

function renderizarPreviewChamado() {
  if (!previewFotosChamado) return;
  previewFotosChamado.textContent = "";
  fotosChamadoSelecionadas.forEach((arquivo, indice) => {
    const item = document.createElement("div");
    item.className = "preview-item";

    const img = document.createElement("img");
    img.className = "foto-miniatura";
    img.alt = arquivo.name || "Pré-visualização da foto";
    img.src = urlsPreviewChamado[indice].url;

    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "remover-foto";
    botao.textContent = "×";
    botao.setAttribute("aria-label", "Remover foto");
    botao.addEventListener("click", () => removerFotoChamado(indice));

    item.appendChild(img);
    item.appendChild(botao);
    previewFotosChamado.appendChild(item);
  });
}

function removerFotoChamado(indice) {
  const removida = urlsPreviewChamado.splice(indice, 1)[0];
  if (removida) URL.revokeObjectURL(removida.url);
  fotosChamadoSelecionadas.splice(indice, 1);
  renderizarPreviewChamado();
}

function adicionarFotosChamado(lista) {
  for (const arquivo of lista) {
    if (!arquivo.type || !arquivo.type.startsWith("image/")) continue;
    fotosChamadoSelecionadas.push(arquivo);
    urlsPreviewChamado.push({ url: URL.createObjectURL(arquivo) });
  }
  renderizarPreviewChamado();
}

if (campoCameraChamado) {
  campoCameraChamado.addEventListener("change", () => {
    adicionarFotosChamado(campoCameraChamado.files);
    // Limpa o campo para permitir fotografar de novo e somar à lista
    campoCameraChamado.value = "";
  });
}
if (campoGaleriaChamado) {
  campoGaleriaChamado.addEventListener("change", () => {
    adicionarFotosChamado(campoGaleriaChamado.files);
    campoGaleriaChamado.value = "";
  });
}

async function enviarFotoDoChamado(idChamado, arquivo) {
  const dados = new FormData();
  dados.append("foto", arquivo);
  // Sem "Content-Type": quem define multipart é o FormData.
  const resposta = await fetch("/chamados/" + idChamado + "/fotos", {
    method: "POST",
    headers: { Authorization: "Bearer " + localStorage.getItem("token") },
    body: dados,
  });
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => ({}));
    throw new Error(erro.detail || "Não foi possível enviar a foto.");
  }
}

async function carregarFotoDeChamado(idChamado, nomeArquivo, img) {
  try {
    const resposta = await fetch(
      "/chamados/" + idChamado + "/fotos/" + encodeURIComponent(nomeArquivo),
      { headers: cabecalhoAuth() }
    );
    if (!resposta.ok) {
      img.alt = "Foto indisponível.";
      return;
    }
    const blob = await resposta.blob();
    const url = URL.createObjectURL(blob);
    urlsFotosAbertas.push(url);
    img.src = url;
  } catch (erro) {
    img.alt = "Foto indisponível.";
  }
}

// ---- Visualização ampliada (lightbox) — mesmo recurso da Prevenção ----
// A miniatura, ao ser tocada, abre em tela cheia a MESMA imagem já
// baixada (blob), sem nova requisição. Tocar fora da foto fecha.
let overlayFotoChamado = null;

function abrirFotoAmpliadaChamado(urlFoto) {
  if (!urlFoto) return;
  if (!overlayFotoChamado) {
    overlayFotoChamado = document.createElement("div");
    overlayFotoChamado.id = "overlay-foto";
    overlayFotoChamado.addEventListener("click", fecharFotoAmpliadaChamado);
    document.body.appendChild(overlayFotoChamado);
  }
  overlayFotoChamado.textContent = "";
  const img = document.createElement("img");
  img.src = urlFoto;
  img.alt = "Foto do chamado";
  overlayFotoChamado.appendChild(img);
  overlayFotoChamado.classList.add("aberto");
}

function fecharFotoAmpliadaChamado() {
  if (overlayFotoChamado) overlayFotoChamado.classList.remove("aberto");
}

function renderizarFotosEm(containerId, idChamado, fotos) {
  const divFotos = document.getElementById(containerId);
  if (!divFotos) return;
  // Libera os blobs da renderização anterior antes de trocar o conteúdo
  for (const url of urlsFotosAbertas) URL.revokeObjectURL(url);
  urlsFotosAbertas = [];
  divFotos.textContent = "";
  if (!fotos.length) {
    const p = document.createElement("p");
    p.className = "sem-foto";
    p.textContent = "Nenhuma foto anexada.";
    divFotos.appendChild(p);
    return;
  }
  for (const f of fotos) {
    const img = document.createElement("img");
    img.className = "foto-miniatura";
    img.alt = f.nome_original || "Foto do chamado";
    img.addEventListener("click", () => abrirFotoAmpliadaChamado(img.src));
    divFotos.appendChild(img);
    carregarFotoDeChamado(idChamado, f.nome_arquivo, img);
  }
}

// ---- Unidades ativas no formulário de novo chamado ----
// Gerente de Loja só vê (e só consegue abrir chamado para) a própria loja.
async function carregarUnidadesFormulario() {
  const select = document.getElementById("unidade");
  if (!select) return;
  const unidadeFixa = ehGerente()
    ? Number(localStorage.getItem("unidadeId")) || null
    : null;
  try {
    const resposta = await fetch("/unidades", { headers: cabecalhoAuth() });
    if (!resposta.ok) return;
    const unidades = await resposta.json();
    if (unidadeFixa) select.textContent = "";
    for (const u of unidades) {
      if (!u.ativa) continue;
      if (unidadeFixa && u.id !== unidadeFixa) continue;
      const opcao = document.createElement("option");
      opcao.value = u.id;
      opcao.textContent = u.nome;
      select.appendChild(opcao);
    }
    if (unidadeFixa && select.options.length) {
      select.selectedIndex = 0;
      select.disabled = true; // valor continua sendo lido pelo JavaScript
    }
  } catch (erro) {
    // sem unidades no select; o backend recusa o chamado sem unidade
  }
}

function renderizarChamados(container, itens, vazio, funcaoAbrir) {
  container.textContent = "";
  if (!itens.length) {
    const p = document.createElement("p");
    p.textContent = vazio;
    container.appendChild(p);
    return;
  }
  container.innerHTML = itens
    .map(
      (c) => `
    <div class="chamado" data-id="${c.id}">
      <h3>#${c.id} — ${esc(c.titulo)}</h3>
      <p class="meta">${esc(c.categoria)}${c.unidade_nome ? " · " + esc(c.unidade_nome) : ""}${c.solicitante_nome ? " · solicitante: " + esc(c.solicitante_nome) : ""} · aberto em ${new Date(c.criado_em).toLocaleString("pt-BR")}</p>
      <span class="selo ${esc(c.status)}">${esc(c.status)}</span>
    </div>`
    )
    .join("");
  container.querySelectorAll(".chamado").forEach((el) =>
    el.addEventListener("click", () => funcaoAbrir(Number(el.dataset.id)))
  );
}

async function carregarMeusChamados() {
  const msgLista = document.getElementById("msg-lista");
  try {
    const resposta = await fetch("/chamados/meus", { headers: cabecalhoAuth() });
    if (resposta.status === 401) {
      window.location.href = "/static/index.html";
      return;
    }
    const todos = await resposta.json();
    const ativos = todos.filter((c) => c.status !== "resolvido");
    const resolvidos = todos.filter((c) => c.status === "resolvido");
    renderizarChamados(
      listaChamados,
      ativos,
      "Nenhum chamado em aberto. Abra um no formulário acima.",
      (id) => abrirDetalhe(id)
    );
    renderizarChamados(
      document.getElementById("lista-historico"),
      resolvidos,
      "Nenhum chamado resolvido ainda.",
      (id) => abrirDetalhe(id)
    );
  } catch (erro) {
    msgLista.textContent = "Falha ao carregar chamados.";
    msgLista.className = "msg erro";
  }
}

async function abrirDetalhe(id) {
  try {
    const resposta = await fetch("/chamados/" + id, { headers: cabecalhoAuth() });
    if (!resposta.ok) return;
    const dados = await resposta.json();
    chamadoAbertoId = id;
    document.getElementById("detalhe-titulo").textContent =
      "#" + dados.chamado.id + " — " + dados.chamado.titulo;
    document.getElementById("detalhe-info").textContent = infoChamado(dados.chamado);
    document.getElementById("detalhe-descricao").textContent = dados.chamado.descricao;
    const formStatusUsuario = document.getElementById("form-status-usuario");
    if (formStatusUsuario && localStorage.getItem("isAdmin") === "1") {
      document.getElementById("novo-status-usuario").value = dados.chamado.status;
      formStatusUsuario.classList.remove("oculto");
    }
    aplicarBloqueioResolvido(dados.chamado.status, "form-mensagem", "aviso-resolvido");
    chatAssinatura = JSON.stringify([
      dados.mensagens,
      dados.eventos,
      dados.chamado.status,
    ]);
    renderizarMensagensEm("detalhe-mensagens", dados.mensagens);
    renderizarEventosEm("detalhe-eventos", dados.eventos);
    renderizarFotosEm("detalhe-fotos", id, dados.fotos || []);
    mostrarSecao(document.getElementById("secao-detalhe"));
  } catch (erro) {
    // detalhe falhou; a lista continua funcionando
  }
}

function infoChamado(c) {
  return (
    c.categoria +
    (c.unidade_nome ? " · " + c.unidade_nome : "") +
    (c.solicitante_nome ? " · solicitante: " + c.solicitante_nome : "") +
    " · status: " +
    c.status
  );
}

const formMensagem = document.getElementById("form-mensagem");
if (formMensagem) {
  formMensagem.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!chamadoAbertoId) return;
    const campo = document.getElementById("mensagem");
    const msgChat = document.getElementById("msg-mensagem");
    try {
      const resposta = await fetch("/chamados/" + chamadoAbertoId + "/mensagens", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({ mensagem: campo.value.trim() }),
      });
      if (resposta.ok) {
        campo.value = "";
        if (msgChat) msgChat.textContent = "";
        abrirDetalhe(chamadoAbertoId);
      } else {
        const dados = await resposta.json().catch(() => ({}));
        if (msgChat) {
          msgChat.textContent = dados.detail || "Não foi possível enviar a mensagem.";
          msgChat.className = "msg erro";
        }
      }
    } catch (erro) {
      if (msgChat) {
        msgChat.textContent = "Falha de conexão com o servidor.";
        msgChat.className = "msg erro";
      }
    }
  });
}

// ---- Painel do admin ----
const listaTodos = document.getElementById("lista-todos");
if (listaTodos) {
  if (localStorage.getItem("token") && localStorage.getItem("isAdmin") === "1") {
    carregarTodosChamados();
  } else {
    window.location.href = "/static/index.html";
  }
  const btnSairAdmin = document.getElementById("btn-sair-admin");
  if (btnSairAdmin)
    btnSairAdmin.addEventListener("click", () => {
      esquecerSessao();
      window.location.href = "/static/index.html";
    });
}

const btnInicioAdmin = document.getElementById("btn-inicio-admin");
if (btnInicioAdmin) {
  btnInicioAdmin.addEventListener("click", () => {
    irParaPrincipal();
    carregarTodosChamados();
  });
}

async function carregarTodosChamados() {
  const msgAdmin = document.getElementById("msg-admin");
  try {
    const resposta = await fetch("/chamados/todos", { headers: cabecalhoAuth() });
    if (resposta.status === 401 || resposta.status === 403) {
      window.location.href = "/static/index.html";
      return;
    }
    const todos = await resposta.json();
    const ativos = todos.filter((c) => c.status !== "resolvido");
    const resolvidos = todos.filter((c) => c.status === "resolvido");
    renderizarChamados(
      listaTodos,
      ativos,
      "Nenhum chamado em aberto.",
      (id) => abrirDetalheAdmin(id)
    );
    renderizarChamados(
      document.getElementById("lista-historico-admin"),
      resolvidos,
      "Nenhum chamado resolvido ainda.",
      (id) => abrirDetalheAdmin(id)
    );
  } catch (erro) {
    msgAdmin.textContent = "Falha ao carregar chamados.";
    msgAdmin.className = "msg erro";
  }
}

async function abrirDetalheAdmin(id) {
  try {
    const resposta = await fetch("/chamados/" + id, { headers: cabecalhoAuth() });
    if (!resposta.ok) return;
    const dados = await resposta.json();
    chamadoAdminId = id;
    document.getElementById("detalhe-titulo-admin").textContent =
      "#" + dados.chamado.id + " — " + dados.chamado.titulo;
    document.getElementById("detalhe-info-admin").textContent = infoChamado(dados.chamado);
    document.getElementById("novo-status").value = dados.chamado.status;
    document.getElementById("detalhe-descricao-admin").textContent = dados.chamado.descricao;
    aplicarBloqueioResolvido(dados.chamado.status, "form-mensagem-admin", "aviso-resolvido-admin");
    chatAssinatura = JSON.stringify([
      dados.mensagens,
      dados.eventos,
      dados.chamado.status,
    ]);
    renderizarMensagensEm("detalhe-mensagens-admin", dados.mensagens);
    renderizarEventosEm("detalhe-eventos-admin", dados.eventos);
    renderizarFotosEm("detalhe-fotos-admin", id, dados.fotos || []);
    mostrarSecao(document.getElementById("secao-detalhe-admin"));
  } catch (erro) {
    // detalhe falhou; a lista continua funcionando
  }
}

const formStatus = document.getElementById("form-status");
if (formStatus) {
  formStatus.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!chamadoAdminId) return;
    const msgStatus = document.getElementById("msg-status");
    try {
      const resposta = await fetch("/chamados/" + chamadoAdminId + "/status", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({ novo_status: document.getElementById("novo-status").value }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        msgStatus.textContent = dados.detail || "Não foi possível alterar o status.";
        msgStatus.className = "msg erro";
        return;
      }
      msgStatus.textContent = "Status alterado para " + dados.status + ".";
      msgStatus.className = "msg ok";
      document.getElementById("detalhe-info-admin").textContent = infoChamado(dados);
      aplicarBloqueioResolvido(dados.status, "form-mensagem-admin", "aviso-resolvido-admin");
      carregarTodosChamados();
    } catch (erro) {
      msgStatus.textContent = "Falha de conexão com o servidor.";
      msgStatus.className = "msg erro";
    }
  });
}

const formMensagemAdmin = document.getElementById("form-mensagem-admin");
if (formMensagemAdmin) {
  formMensagemAdmin.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!chamadoAdminId) return;
    const campo = document.getElementById("mensagem-admin");
    const msgChat = document.getElementById("msg-mensagem-admin");
    try {
      const resposta = await fetch("/chamados/" + chamadoAdminId + "/mensagens", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({ mensagem: campo.value.trim() }),
      });
      if (resposta.ok) {
        campo.value = "";
        if (msgChat) msgChat.textContent = "";
        abrirDetalheAdmin(chamadoAdminId);
      } else {
        const dados = await resposta.json().catch(() => ({}));
        if (msgChat) {
          msgChat.textContent = dados.detail || "Não foi possível enviar a mensagem.";
          msgChat.className = "msg erro";
        }
      }
    } catch (erro) {
      if (msgChat) {
        msgChat.textContent = "Falha de conexão com o servidor.";
        msgChat.className = "msg erro";
      }
    }
  });
}

// ---- Navegação: Histórico ----
const btnHistorico = document.getElementById("btn-historico");
if (btnHistorico) {
  btnHistorico.addEventListener("click", () => {
    carregarMeusChamados();
    mostrarSecao(document.getElementById("secao-historico"));
  });
}

const btnHistoricoAdmin = document.getElementById("btn-historico-admin");
if (btnHistoricoAdmin) {
  btnHistoricoAdmin.addEventListener("click", () => {
    carregarTodosChamados();
    carregarMetricas();
    mostrarSecao(document.getElementById("secao-historico-admin"));
  });
}

// ---- Métricas mensais (tela de Histórico do admin) ----
const NOMES_MESES = [
  "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
  "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
];
let abaAnoMetricas = null;

function linhaMensagemMetricas(corpo, texto) {
  corpo.textContent = "";
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = 3;
  td.textContent = texto;
  tr.appendChild(td);
  corpo.appendChild(tr);
}

async function carregarMetricas() {
  const corpo = document.getElementById("corpo-metricas");
  const abas = document.getElementById("abas-anos-metricas");
  if (!corpo) return;
  try {
    const resposta = await fetch("/admin/metricas", { headers: cabecalhoAuth() });
    if (!resposta.ok) {
      if (abas) abas.textContent = "";
      linhaMensagemMetricas(corpo, "Erro ao carregar métricas (HTTP " + resposta.status + ").");
      return;
    }
    const linhas = await resposta.json();
    if (!linhas.length) {
      if (abas) abas.textContent = "";
      linhaMensagemMetricas(corpo, "Sem dados ainda.");
      return;
    }

    // agrupa por ano: { "2026": [ {mes, abertos, resolvidos}, ... ] }
    const porAno = {};
    for (const linha of linhas) {
      const ano = linha.mes.slice(0, 4);
      if (!porAno[ano]) porAno[ano] = [];
      porAno[ano].push(linha);
    }
    const anos = Object.keys(porAno).sort((a, b) => b.localeCompare(a));
    const anoCorrente = String(new Date().getFullYear());
    if (!abaAnoMetricas || !porAno[abaAnoMetricas]) {
      abaAnoMetricas = porAno[anoCorrente] ? anoCorrente : anos[0];
    }

    if (abas) {
      abas.textContent = "";
      for (const ano of anos) {
        const btn = document.createElement("button");
        btn.textContent = ano;
        btn.className = "aba-ano" + (ano === abaAnoMetricas ? " ativa" : "");
        btn.addEventListener("click", () => {
          abaAnoMetricas = ano;
          carregarMetricas();
        });
        abas.appendChild(btn);
      }
    }

    corpo.textContent = "";
    const doAno = [...porAno[abaAnoMetricas]].sort((a, b) => a.mes.localeCompare(b.mes));
    for (const linha of doAno) {
      const nomeMes = NOMES_MESES[Number(linha.mes.slice(5, 7)) - 1];
      const tr = document.createElement("tr");
      const tdMes = document.createElement("td");
      tdMes.textContent = nomeMes;
      tr.appendChild(tdMes);
      for (const valor of [String(linha.abertos), String(linha.resolvidos)]) {
        const td = document.createElement("td");
        td.textContent = valor;
        tr.appendChild(td);
      }
      corpo.appendChild(tr);
    }
  } catch (erro) {
    linhaMensagemMetricas(corpo, "Falha de conexão ao carregar métricas.");
  }
}

// ---- Alterar status pela tela do usuário (somente admin) ----
const formStatusUsuario = document.getElementById("form-status-usuario");
if (formStatusUsuario) {
  formStatusUsuario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (!chamadoAbertoId) return;
    const msgStatusUsuario = document.getElementById("msg-status-usuario");
    try {
      const resposta = await fetch("/chamados/" + chamadoAbertoId + "/status", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({
          novo_status: document.getElementById("novo-status-usuario").value,
        }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        msgStatusUsuario.textContent = dados.detail || "Não foi possível alterar o status.";
        msgStatusUsuario.className = "msg erro";
        return;
      }
      msgStatusUsuario.textContent = "Status alterado para " + dados.status + ".";
      msgStatusUsuario.className = "msg ok";
      document.getElementById("novo-status-usuario").value = dados.status;
      document.getElementById("detalhe-info").textContent = infoChamado(dados);
      aplicarBloqueioResolvido(dados.status, "form-mensagem", "aviso-resolvido");
      carregarMeusChamados();
    } catch (erro) {
      msgStatusUsuario.textContent = "Falha de conexão com o servidor.";
      msgStatusUsuario.className = "msg erro";
    }
  });
}

// ---- Gestão de unidades (admin) ----
async function carregarUnidades() {
  const lista = document.getElementById("lista-unidades");
  if (!lista) return;
  try {
    const resposta = await fetch("/unidades/admin", { headers: cabecalhoAuth() });
    if (resposta.status === 401 || resposta.status === 403) {
      window.location.href = "/static/index.html";
      return;
    }
    const unidades = await resposta.json();
    lista.textContent = "";
    if (!unidades.length) {
      const p = document.createElement("p");
      p.textContent = "Nenhuma unidade cadastrada ainda.";
      lista.appendChild(p);
      return;
    }
    for (const u of unidades) {
      const div = document.createElement("div");
      div.className = "chamado";

      const h3 = document.createElement("h3");
      h3.textContent = u.nome;
      div.appendChild(h3);

      const selo = document.createElement("span");
      selo.className = "selo " + (u.ativa ? "aberto" : "resolvido");
      selo.textContent = u.ativa ? "ativa" : "inativa";
      div.appendChild(selo);

      const acoes = document.createElement("p");
      acoes.className = "meta acoes-unidade";

      const btnAtiva = document.createElement("button");
      btnAtiva.textContent = u.ativa ? "Desativar" : "Ativar";
      btnAtiva.addEventListener("click", () => alterarUnidade(u.id, { ativa: !u.ativa }));

      const btnRenomear = document.createElement("button");
      btnRenomear.textContent = "Renomear";
      btnRenomear.addEventListener("click", () => {
        const novo = prompt("Novo nome da unidade:", u.nome);
        if (novo && novo.trim() && novo.trim() !== u.nome) {
          alterarUnidade(u.id, { nome: novo.trim() });
        }
      });

      acoes.appendChild(btnAtiva);
      acoes.appendChild(btnRenomear);
      div.appendChild(acoes);
      lista.appendChild(div);
    }
  } catch (erro) {
    lista.textContent = "";
    const p = document.createElement("p");
    p.textContent = "Falha ao carregar unidades.";
    lista.appendChild(p);
  }
}

async function alterarUnidade(id, dados) {
  try {
    const resposta = await fetch("/unidades/" + id, {
      method: "PUT",
      headers: cabecalhoAuth(),
      body: JSON.stringify(dados),
    });
    const corpo = await resposta.json();
    if (!resposta.ok) {
      alert(corpo.detail || "Não foi possível atualizar a unidade.");
      return;
    }
    unidadesCache = null; // recarrega o cache usado nos selects de usuários
    carregarUnidades();
  } catch (erro) {
    alert("Falha de conexão com o servidor.");
  }
}

const formNovaUnidade = document.getElementById("form-nova-unidade");
if (formNovaUnidade) {
  formNovaUnidade.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const msgUnidade = document.getElementById("msg-unidade");
    const campo = document.getElementById("nome-unidade");
    try {
      const resposta = await fetch("/unidades", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify({ nome: campo.value.trim() }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) {
        msgUnidade.textContent = dados.detail || "Não foi possível criar a unidade.";
        msgUnidade.className = "msg erro";
        return;
      }
      msgUnidade.textContent = "Unidade \"" + dados.nome + "\" criada.";
      msgUnidade.className = "msg ok";
      unidadesCache = null;
      formNovaUnidade.reset();
      carregarUnidades();
    } catch (erro) {
      msgUnidade.textContent = "Falha de conexão com o servidor.";
      msgUnidade.className = "msg erro";
    }
  });
}

const btnUnidadesAdmin = document.getElementById("btn-unidades-admin");
if (btnUnidadesAdmin) {
  btnUnidadesAdmin.addEventListener("click", () => {
    carregarUnidades();
    mostrarSecao(document.getElementById("secao-unidades-admin"));
  });
}

// ---- Usuários: criação, edição, bloqueio e reset de senha (admin) ----
let unidadesCache = null;

async function obterUnidades() {
  if (unidadesCache) return unidadesCache;
  try {
    const resposta = await fetch("/unidades", { headers: cabecalhoAuth() });
    unidadesCache = resposta.ok ? await resposta.json() : [];
  } catch (erro) {
    unidadesCache = [];
  }
  return unidadesCache;
}

function nomeDoTipo(tipo) {
  const encontrado = TIPOS_USUARIO.find((t) => t.valor === tipo);
  if (tipo === "admin") return "Administrador";
  return encontrado ? encontrado.texto : "Fiscal de Loja";
}

function preencherSelectUnidades(select, selecionadaId) {
  if (!select) return;
  select.textContent = "";
  const vazia = document.createElement("option");
  vazia.value = "";
  vazia.textContent = "Selecione...";
  select.appendChild(vazia);
  for (const u of unidadesCache || []) {
    // unidades inativas não recebem novos vínculos, mas a unidade atual
    // do usuário editado precisa aparecer para não sumir do select
    if (!u.ativa && u.id !== selecionadaId) continue;
    const opcao = document.createElement("option");
    opcao.value = u.id;
    opcao.textContent = u.nome;
    if (selecionadaId != null && u.id === selecionadaId) opcao.selected = true;
    select.appendChild(opcao);
  }
}

async function carregarUsuarios() {
  const lista = document.getElementById("lista-usuarios");
  if (!lista) return;
  try {
    const resposta = await fetch("/admin/usuarios", { headers: cabecalhoAuth() });
    if (resposta.status === 401 || resposta.status === 403) {
      window.location.href = "/static/index.html";
      return;
    }
    await obterUnidades();
    const usuarios = await resposta.json();
    lista.textContent = "";
    if (!usuarios.length) {
      const p = document.createElement("p");
      p.textContent = "Nenhum usuário cadastrado ainda.";
      lista.appendChild(p);
      return;
    }
    for (const u of usuarios) {
      const div = document.createElement("div");
      div.className = "chamado";

      const h3 = document.createElement("h3");
      h3.textContent = u.nome;
      div.appendChild(h3);

      const meta = document.createElement("p");
      meta.className = "meta";
      meta.textContent =
        "Login: " + u.matricula +
        (u.cargo ? " · " + u.cargo : "") +
        " · Unidade: " + (u.unidade_nome || "—") +
        (u.is_active ? "" : " · INATIVO") +
        (u.must_change_password ? " · Caso resete sua senha, a troca é obrigatória no próximo login" : "");
      div.appendChild(meta);

      const selo = document.createElement("span");
      selo.className =
        "selo " +
        (u.tipo === "admin"
          ? "em_atendimento"
          : u.tipo === "prevencao"
          ? "aberto"
          : u.tipo === "gerente"
          ? "resolvido"
          : "fechado");
      selo.textContent = nomeDoTipo(u.tipo);
      div.appendChild(selo);

      if (u.is_admin) {
        const p = document.createElement("p");
        p.className = "meta";
        p.textContent = "Você";
        div.appendChild(p);
      } else {
        const acoes = document.createElement("p");
        acoes.className = "meta acoes-unidade";

        const btnEditar = document.createElement("button");
        btnEditar.textContent = "Editar";
        btnEditar.addEventListener("click", () => alternarFormularioEdicao(u, div));
        acoes.appendChild(btnEditar);

        const btnBloquear = document.createElement("button");
        btnBloquear.textContent = u.is_active ? "Bloquear" : "Desbloquear";
        btnBloquear.addEventListener("click", () =>
          alternarBloqueio(u.id, u.nome, u.is_active)
        );
        acoes.appendChild(btnBloquear);

        const btnResetSenha = document.createElement("button");
        btnResetSenha.textContent = "Resetar senha";
        btnResetSenha.addEventListener("click", () => resetarSenha(u.id, u.nome));
        acoes.appendChild(btnResetSenha);

        div.appendChild(acoes);
      }

      lista.appendChild(div);
    }
  } catch (erro) {
    lista.textContent = "";
    const p = document.createElement("p");
    p.textContent = "Falha ao carregar usuários.";
    lista.appendChild(p);
  }
}

// Formulário de edição embutido no cartão do usuário
function alternarFormularioEdicao(u, cartao) {
  const existente = cartao.querySelector(".form-editar-usuario");
  if (existente) {
    existente.remove();
    return;
  }

  const formulario = document.createElement("form");
  formulario.className = "form-editar-usuario";

  const rotuloMatricula = document.createElement("label");
  rotuloMatricula.textContent = "Login (não pode ser alterado)";
  formulario.appendChild(rotuloMatricula);
  const campoMatricula = document.createElement("input");
  campoMatricula.value = u.matricula;
  campoMatricula.disabled = true;
  formulario.appendChild(campoMatricula);

  const rotuloNome = document.createElement("label");
  rotuloNome.textContent = "Nome completo";
  formulario.appendChild(rotuloNome);
  const campoNome = document.createElement("input");
  campoNome.maxLength = 150;
  campoNome.value = u.nome;
  formulario.appendChild(campoNome);

  const rotuloCargo = document.createElement("label");
  rotuloCargo.textContent = "Cargo";
  formulario.appendChild(rotuloCargo);
  const campoCargo = document.createElement("input");
  campoCargo.maxLength = 120;
  campoCargo.value = u.cargo || "";
  formulario.appendChild(campoCargo);

  const rotuloUnidade = document.createElement("label");
  rotuloUnidade.textContent = "Unidade";
  formulario.appendChild(rotuloUnidade);
  const selectUnidade = document.createElement("select");
  formulario.appendChild(selectUnidade);
  preencherSelectUnidades(selectUnidade, u.unidade_id);

  const rotuloTipo = document.createElement("label");
  rotuloTipo.textContent = "Tipo de usuário";
  formulario.appendChild(rotuloTipo);
  const selectTipo = document.createElement("select");
  preencherSelectTipos(selectTipo, u.tipo);
  formulario.appendChild(selectTipo);

  const botaoSalvar = document.createElement("button");
  botaoSalvar.type = "submit";
  botaoSalvar.className = "botao-primario";
  botaoSalvar.textContent = "Salvar alterações";
  formulario.appendChild(botaoSalvar);

  const botaoCancelar = document.createElement("button");
  botaoCancelar.type = "button";
  botaoCancelar.textContent = "Cancelar";
  botaoCancelar.addEventListener("click", () => formulario.remove());
  formulario.appendChild(botaoCancelar);

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const unidadeId = Number(selectUnidade.value);
    if (!campoNome.value.trim() || !campoCargo.value.trim() || !unidadeId) {
      alert("Preencha nome, cargo e unidade.");
      return;
    }
    try {
      const resposta = await fetch("/admin/usuarios/" + u.id, {
        method: "PUT",
        headers: cabecalhoAuth(),
        body: JSON.stringify({
          nome: campoNome.value.trim(),
          cargo: campoCargo.value.trim(),
          unidade_id: unidadeId,
          tipo: selectTipo.value,
        }),
      });
      const dados = await resposta.json().catch(() => ({}));
      if (!resposta.ok) {
        alert(textoErro(dados, "Não foi possível salvar as alterações."));
        return;
      }
      alert(dados.mensagem || "Usuário atualizado.");
      carregarUsuarios();
    } catch (erro) {
      alert("Falha de conexão com o servidor.");
    }
  });

  cartao.appendChild(formulario);
}

async function alternarBloqueio(id, nome, ativoAgora) {
  const acao = ativoAgora ? "bloquear" : "desbloquear";
  const pergunta = ativoAgora
    ? "Bloquear o acesso de " + nome + "? A conta deixa de entrar, mas o histórico dele é mantido."
    : "Desbloquear o acesso de " + nome + "?";
  if (!confirm(pergunta)) return;
  try {
    const resposta = await fetch("/admin/usuarios/" + id + "/" + acao, {
      method: "POST",
      headers: cabecalhoAuth(),
    });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) {
      alert(dados.detail || "Não foi possível atualizar o acesso.");
      return;
    }
    alert(dados.mensagem || "Acesso atualizado.");
    carregarUsuarios();
  } catch (erro) {
    alert("Falha de conexão com o servidor.");
  }
}

// Reset de senha para a senha padrão + troca obrigatória no próximo login
async function resetarSenha(id, nome) {
  if (!confirm("Resetar a senha de " + nome + " para a senha padrão? A pessoa será obrigada a trocá-la no próximo login.")) {
    return;
  }
  try {
    const resposta = await fetch("/admin/usuarios/" + id + "/resetar-senha", {
      method: "POST",
      headers: cabecalhoAuth(),
    });
    const dados = await resposta.json();
    if (!resposta.ok) {
      alert(dados.detail || "Não foi possível resetar a senha.");
      return;
    }
    alert(dados.mensagem);
    carregarUsuarios();
  } catch (erro) {
    alert("Falha de conexão com o servidor.");
  }
}

const formNovoUsuario = document.getElementById("form-novo-usuario");
if (formNovoUsuario) {
  formNovoUsuario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const msgUsuario = document.getElementById("msg-novo-usuario");
    const unidadeId = Number(document.getElementById("nova-unidade").value);
    if (!unidadeId) {
      msgUsuario.textContent = "Selecione a unidade do colaborador.";
      msgUsuario.className = "msg erro";
      return;
    }
    const corpo = {
      matricula: document.getElementById("nova-matricula").value.trim(),
      nome: document.getElementById("nova-nome").value.trim(),
      cargo: document.getElementById("nova-cargo").value.trim(),
      unidade_id: unidadeId,
      tipo: document.getElementById("nova-tipo").value,
    };
    const senha = document.getElementById("nova-senha").value;
    if (senha) corpo.senha = senha;

    msgUsuario.textContent = "Criando...";
    msgUsuario.className = "msg";
    try {
      const resposta = await fetch("/admin/usuarios", {
        method: "POST",
        headers: cabecalhoAuth(),
        body: JSON.stringify(corpo),
      });
      const dados = await resposta.json().catch(() => ({}));
      if (!resposta.ok) {
        msgUsuario.textContent = textoErro(dados, "Não foi possível criar o usuário.");
        msgUsuario.className = "msg erro";
        return;
      }
      msgUsuario.textContent =
        dados.mensagem ||
        "Usuário criado! O acesso será feito com a senha definida.";
      msgUsuario.className = "msg ok";
      alternarAbaUsuarios("lista");
      carregarUsuarios();
    } catch (erro) {
      msgUsuario.textContent = "Falha de conexão com o servidor.";
      msgUsuario.className = "msg erro";
    }
  });
}

// ---- Abas da área de Usuários: lista / novo usuário ----
// Mesmo padrão das abas da Prevenção: um botão leva ao formulário
// de criação e o outro volta para a lista; entrar na lista recarrega
// os usuários automaticamente.
const botoesAbaUsuarios = document.querySelectorAll(
  "#secao-usuarios-admin .aba-prevencao"
);
const secoesAbaUsuarios = {
  lista: document.getElementById("aba-lista-usuarios"),
  novo: document.getElementById("aba-novo-usuario"),
};

function alternarAbaUsuarios(nome) {
  botoesAbaUsuarios.forEach((botao) => {
    const ativo = botao.dataset.aba === nome;
    botao.classList.toggle("ativa", ativo);
    botao.setAttribute("aria-selected", ativo ? "true" : "false");
  });
  for (const chave in secoesAbaUsuarios) {
    if (secoesAbaUsuarios[chave]) {
      secoesAbaUsuarios[chave].classList.toggle("ativa", chave === nome);
    }
  }
  if (nome === "lista") carregarUsuarios();
}

const btnUsuariosAdmin = document.getElementById("btn-usuarios-admin");
if (btnUsuariosAdmin) {
  btnUsuariosAdmin.addEventListener("click", async () => {
    await obterUnidades();
    preencherSelectUnidades(document.getElementById("nova-unidade"), null);
    mostrarSecao(document.getElementById("secao-usuarios-admin"));
    alternarAbaUsuarios("lista");
  });
}

// ---- Botão do chat de Prevenção no menu (Prevenção, Gerente e admin) ----
const btnPrevencao = document.getElementById("btn-prevencao");
if (btnPrevencao) {
  const podeVer =
    localStorage.getItem("isPrevencao") === "1" ||
    localStorage.getItem("isAdmin") === "1" ||
    ehGerente();
  btnPrevencao.classList.toggle("oculto", !podeVer);
  btnPrevencao.addEventListener("click", () => {
    window.location.href = "/static/prevencao.html";
  });
}