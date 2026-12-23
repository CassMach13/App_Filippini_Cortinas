// O que a costureira e o instalador recebem: dados do PDF e mensagem do WhatsApp, sem tela nem rede.
// Nenhum valor em dinheiro, comissão, custo ou fornecedor sai daqui. A costureira também não recebe o
// cliente nem as instruções escritas para o instalador.
import { obterItensDoPedido, pedidoEstaCancelado, pedidoEstaConfirmado } from './order-domain.js';
import { normalizarUnidadeMedida } from './pricing-domain.js';
import { EMPRESA, TAMANHO_MAXIMO_LINK, formatarDataDaProposta, gerarLinkDeEnvio, limparTexto } from './proposal-domain.js';

export const SERVICOS = Object.freeze({
    costureira: { titulo: 'Costura', arquivo: 'Costura', finalidade: 'costura', campoNome: 'nomeCostureira', campoCelular: 'celularCostureira' },
    instalador: { titulo: 'Instalação', arquivo: 'Instalacao', finalidade: 'instalação', campoNome: 'nomeInstalador', campoCelular: 'celularInstalador' }
});

const formatadorDeQuantidade = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 3 });
const formatadorDeMedida = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 3 });

export function descreverBloqueioDeServico(orcamento) {
    // '' quando pode enviar; senão, o motivo em uma frase para o usuário.
    if (!orcamento) return 'Selecione um orçamento.';
    if (pedidoEstaCancelado(orcamento)) return 'Pedido cancelado: não há o que enviar.';
    if (!pedidoEstaConfirmado(orcamento)) return 'Transforme o orçamento em pedido antes de enviar à costureira ou ao instalador.';
    if (obterItensDoPedido(orcamento).length === 0) return 'O pedido não possui itens para enviar.';
    return '';
}

export function descreverMedida(item) {
    const quantidade = Number(item.quantidade) || 0;
    const largura = Number(item.largura) || 0;
    const altura = Number(item.altura) || 0;

    switch (normalizarUnidadeMedida(item.unidadeMedida)) {
        case 'MetroLinear':
            // A `altura` gravada aqui é a largura do rolo. Fica de fora para não parecer a altura da cortina.
            return `${formatadorDeQuantidade.format(quantidade)} m`;
        case 'MetroQuadrado':
            return `${formatadorDeQuantidade.format(quantidade)} ${quantidade === 1 ? 'peça' : 'peças'}`
                + (largura > 0 && altura > 0
                    ? ` de ${formatadorDeMedida.format(largura)} m (largura) x ${formatadorDeMedida.format(altura)} m (altura)`
                    : '');
        case 'Unidade':
            return `${formatadorDeQuantidade.format(quantidade)} un.`;
        default:
            return `${formatadorDeQuantidade.format(quantidade)} ${limparTexto(item.unidadeMedida)}`;
    }
}

function lerAmbiente(ambiente) {
    const local = limparTexto(ambiente);
    return local === 'Não informado' ? '' : local;
}

function nomearGrupo(nome, ambiente) {
    return [limparTexto(nome), lerAmbiente(ambiente) && `(${lerAmbiente(ambiente)})`].filter(Boolean).join(' ');
}

function descreverItem(item, ambienteDoGrupo) {
    const descricao = limparTexto(item.descricao);
    return {
        codigo: limparTexto(item.codigo),
        // Parte do catálogo tem só um ponto no lugar da descrição.
        descricao: /[\p{L}\p{N}]/u.test(descricao) ? descricao : '',
        cor: ['', '-', 'Não Informada'].includes(limparTexto(item.cor)) ? '' : limparTexto(item.cor),
        medida: descreverMedida(item),
        observacao: [
            // Uma peça pode ficar em outro ambiente que não o da cortina.
            lerAmbiente(item.ambiente) !== ambienteDoGrupo && lerAmbiente(item.ambiente) && `Ambiente: ${lerAmbiente(item.ambiente)}`,
            limparTexto(item.observacoes) && `Obs.: ${limparTexto(item.observacoes)}`
        ].filter(Boolean).join('. ')
    };
}

function agruparPorCortina(orcamento, comInstrucoes) {
    const grupos = new Map();
    const abrirGrupo = (chave, nome, ambiente, instrucoes = '') => {
        if (!grupos.has(chave)) {
            grupos.set(chave, { titulo: nomearGrupo(nome, ambiente), ambiente: lerAmbiente(ambiente), itens: [], instrucoes });
        }
        return grupos.get(chave);
    };

    // Os itens vêm do pedido confirmado; as instruções só existem na cortina do orçamento.
    (orcamento.produtosAcabados || []).forEach(({ id, nome, ambiente, observacoes }) => {
        abrirGrupo(`cortina|${id || nome}`, nome, ambiente, comInstrucoes ? String(observacoes ?? '').trim() : '');
    });
    obterItensDoPedido(orcamento).forEach(item => {
        const cortina = item.produtoAcabadoId || item.produtoAcabadoNome;
        const grupo = cortina
            ? abrirGrupo(`cortina|${cortina}`, item.produtoAcabadoNome || 'Cortina', item.ambiente)
            : abrirGrupo(`avulsos|${lerAmbiente(item.ambiente)}`, 'Itens avulsos', item.ambiente);
        grupo.itens.push(descreverItem(item, grupo.ambiente));
    });
    return [...grupos.values()]
        .filter(({ itens, instrucoes }) => itens.length > 0 || instrucoes)
        .map(({ titulo, itens, instrucoes }) => ({ titulo, itens, instrucoes }));
}

export function obterContatosDoPedido(orcamento) {
    // Para os papéis do pedido (fornecedor e retirada). Nome e endereço podem ser corrigidos depois da venda:
    // vale o que está na tela, inclusive quando o campo foi apagado, para um endereço antigo não voltar sem
    // aviso. O que foi gravado na confirmação só serve a documentos em que o campo não existe.
    const info = orcamento?.infoGerais || {};
    const pedido = orcamento?.pedido || {};
    return {
        cliente: {
            nome: limparTexto(info.nomeCliente ?? pedido.cliente?.nome),
            endereco: limparTexto(info.enderecoCliente ?? pedido.cliente?.endereco)
        },
        costureira: {
            nome: limparTexto(info.nomeCostureira ?? pedido.costureira?.nome),
            enderecoEntrega: limparTexto(info.enderecoCostureira ?? pedido.costureira?.enderecoEntrega)
        }
    };
}

export function montarServico(orcamento, tipo, { id } = {}) {
    const { campoNome, campoCelular } = SERVICOS[tipo];
    const info = orcamento.infoGerais || {};
    const pedido = orcamento.pedido || {};
    const ehInstalador = tipo === 'instalador';

    // Nomes, endereços e celulares podem ser corrigidos depois da venda: vale o que está na tela, e o que foi
    // gravado na confirmação só completa o que falta.
    return {
        tipo,
        id: limparTexto(id || orcamento.id),
        nome: limparTexto(info[campoNome]),
        celular: limparTexto(info[campoCelular]),
        cliente: ehInstalador ? limparTexto(info.nomeCliente || pedido.cliente?.nome) : null,
        endereco: ehInstalador
            ? limparTexto(info.enderecoCliente || pedido.cliente?.endereco)
            : limparTexto(info.enderecoCostureira || pedido.costureira?.enderecoEntrega),
        dataInstalacao: ehInstalador ? formatarDataDaProposta(info.dataInstalacao) : null,
        grupos: agruparPorCortina(orcamento, ehInstalador)
    };
}

export function listarDadosDoServico(servico) {
    // Os mesmos rótulos e a mesma ordem na mensagem e no PDF.
    return (servico.tipo === 'instalador'
        ? [['Cliente', servico.cliente], ['Endereço', servico.endereco], ['Data da instalação', servico.dataInstalacao]]
        : [['Entrega do material', servico.endereco]]
    ).filter(([, valor]) => valor);
}

function contarItens(quantidade) {
    return `${quantidade} ${quantidade === 1 ? 'item' : 'itens'}`;
}

function escreverItem({ codigo, descricao, cor, medida, observacao }) {
    return `- ${medida}: ${[[codigo, descricao].filter(Boolean).join(' '), cor].filter(Boolean).join(', ')}`
        + (observacao ? ` (${observacao})` : '');
}

function escreverMensagem(servico, blocosDeItens) {
    return [
        [servico.nome ? `Olá, ${servico.nome}! Tudo bem?` : 'Olá! Tudo bem?'],
        [`Segue o pedido ${servico.id} da ${EMPRESA.nome} para ${SERVICOS[servico.tipo].finalidade}:`],
        listarDadosDoServico(servico).map(([rotulo, valor]) => `${rotulo}: ${valor}`),
        ...blocosDeItens,
        ['Qualquer dúvida, é só me chamar.', EMPRESA.responsavel, EMPRESA.nome]
    ]
        .map(linhas => linhas.filter(Boolean).join('\n'))
        .filter(Boolean)
        .join('\n\n');
}

export function montarMensagemDoServico(servico) {
    const escreverInstrucoes = ({ instrucoes }) => instrucoes && `Instruções: ${instrucoes}`;
    const totalDeItens = servico.grupos.reduce((total, { itens }) => total + itens.length, 0);
    const temInstrucoes = servico.grupos.some(({ instrucoes }) => instrucoes);

    // Da mais completa para a mais curta: vale a primeira que cabe no link.
    const versoes = [
        () => servico.grupos.map(grupo => [`*${grupo.titulo}*`, ...grupo.itens.map(escreverItem), escreverInstrucoes(grupo)]),
        () => [
            ...servico.grupos.map(grupo => [`*${grupo.titulo}*${grupo.itens.length > 0 ? `: ${contarItens(grupo.itens.length)}` : ''}`, escreverInstrucoes(grupo)]),
            ['A lista completa dos itens está no PDF.']
        ],
        () => [[`${contarItens(totalDeItens)}, com a lista completa${temInstrucoes ? ' e as instruções' : ''} no PDF.`]]
    ].map(montar => () => escreverMensagem(servico, montar()));

    const cabe = versoes.find(montar => gerarLinkDeEnvio('', montar()).length <= TAMANHO_MAXIMO_LINK);
    return (cabe || versoes.at(-1))();
}

export function nomearArquivoDoServico(servico) {
    return `${SERVICOS[servico.tipo].arquivo}_${servico.id}.pdf`;
}
