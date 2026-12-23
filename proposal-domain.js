// O que o cliente recebe: dados do PDF e mensagem do WhatsApp, sem tela nem rede.
// Só entram valores cobrados do cliente. Comissão, custo, margem e fornecedor nunca saem daqui.
import {
    calcularTotaisOrcamento,
    orcamentoEstaPerdido,
    pedidoEstaCancelado,
    pedidoEstaConfirmado,
    somarIndicadoresDosItens
} from './order-domain.js';
import { gerarLinkWhatsApp } from './contact-domain.js';

export const EMPRESA = Object.freeze({
    nome: 'Filippini Cortinas',
    responsavel: 'Marcello Machado',
    celular: '(11) 97389-3387',
    email: 'marcello66machado@gmail.com'
});

// O link carrega a mensagem inteira. Acima deste tamanho a lista de produtos vira uma linha só, porque
// endereços muito longos podem ser cortados no caminho até o aplicativo do WhatsApp.
export const TAMANHO_MAXIMO_LINK = 1800;

const formatadorDeMoeda = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

export function limparTexto(valor) {
    return String(valor ?? '').replace(/\s+/g, ' ').trim();
}

export function formatarMoedaDaProposta(valor) {
    // O espaço especial depois de "R$" vira espaço comum, que o WhatsApp e o PDF mostram igual.
    return formatadorDeMoeda.format(Number(valor) || 0).replace(/\s/g, ' ');
}

export function formatarDataDaProposta(data) {
    const partes = /^(\d{4})-(\d{2})-(\d{2})$/.exec(limparTexto(data));
    return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : '';
}

export function descreverBloqueioDeEnvio(orcamento) {
    // '' quando pode enviar; senão, o motivo em uma frase para o usuário.
    if (!orcamento) return 'Selecione um orçamento.';
    if (pedidoEstaCancelado(orcamento)) return 'Pedido cancelado: não há o que enviar ao cliente.';
    if (orcamentoEstaPerdido(orcamento)) return 'Reabra a negociação antes de enviar ao cliente.';
    if (calcularTotaisOrcamento(orcamento).quantidadeItens === 0) return 'Adicione pelo menos um item antes de enviar ao cliente.';
    return '';
}

export function montarProposta(orcamento, { id, detalhada = false, mostrarValoresItens = false } = {}) {
    const totais = calcularTotaisOrcamento(orcamento);
    const totalDosItens = itens => somarIndicadoresDosItens(itens, totais.percentualComissao).precoTotal;
    const info = orcamento.infoGerais || {};
    const comercial = orcamento.infoComercial || {};
    const produtos = orcamento.produtosAcabados || [];
    const avulsos = orcamento.itens || [];

    const detalharItens = itens => (itens || []).map(item => ({
        codigo: limparTexto(item.codigo || item.item),
        descricao: [limparTexto(item.descricao), limparTexto(item.observacoes) && `Obs: ${limparTexto(item.observacoes)}`]
            .filter(Boolean).join(' - '),
        cor: item.cor && item.cor !== 'Não Informada' ? limparTexto(item.cor) : '-',
        unidade: limparTexto(item.unidadeMedida),
        quantidade: Number(item.quantidade) || 0,
        total: mostrarValoresItens ? item.precoTotal : null
    }));
    const nomear = produto => limparTexto(produto.ambiente)
        ? `${limparTexto(produto.nome)} (${limparTexto(produto.ambiente)})`
        : limparTexto(produto.nome);

    return {
        id: limparTexto(id || orcamento.id),
        ehPedido: pedidoEstaConfirmado(orcamento),
        cliente: limparTexto(info.nomeCliente),
        endereco: limparTexto(info.enderecoCliente),
        data: formatarDataDaProposta(info.dataOrcamento),
        validade: formatarDataDaProposta(info.prazoValidade),
        produtos: produtos.map(produto => ({
            titulo: nomear(produto),
            ambiente: limparTexto(produto.ambiente),
            observacao: String(produto.observacoesCliente ?? '').trim(),
            total: totalDosItens(produto.itens)
        })),
        totalAvulsos: avulsos.length > 0 ? totalDosItens(avulsos) : null,
        subtotal: totais.subtotalProdutos,
        descontoPercentual: totais.descontoPercentual,
        descontoValor: totais.descontoValor,
        totalProdutos: totais.totalProdutos,
        totalInstalacao: totais.totalInstalacao,
        totalGeral: totais.totalGeral,
        condicaoPagamento: limparTexto(comercial.condicaoPagamento),
        formaPagamento: limparTexto(comercial.formaPagamento),
        prazoEntrega: limparTexto(info.prazoEntrega),
        observacoes: String(comercial.observacoesComerciais || info.observacoesGerais || '').trim(),
        detalhes: detalhada
            ? [
                ...produtos.map(produto => ({
                    titulo: nomear(produto),
                    itens: detalharItens(produto.itens),
                    subtotal: mostrarValoresItens ? totalDosItens(produto.itens) : null
                })),
                ...(avulsos.length > 0 ? [{ titulo: 'Itens avulsos', itens: detalharItens(avulsos), subtotal: null }] : [])
            ]
            : null
    };
}

function escreverMensagem(proposta, linhasDeProdutos) {
    const documento = proposta.ehPedido ? 'pedido' : 'orçamento';
    const temDesconto = proposta.descontoValor > 0;
    const temInstalacao = proposta.totalInstalacao > 0;
    const pagamento = [proposta.condicaoPagamento, proposta.formaPagamento].filter(Boolean).join(', ');

    const blocos = [
        [proposta.cliente ? `Olá, ${proposta.cliente}! Tudo bem?` : 'Olá! Tudo bem?'],
        [`Segue o ${documento} ${proposta.id} da ${EMPRESA.nome}:`],
        linhasDeProdutos,
        [
            temDesconto && `Subtotal: ${formatarMoedaDaProposta(proposta.subtotal)}`,
            temDesconto && `Desconto (${String(proposta.descontoPercentual).replace('.', ',')}%): ${formatarMoedaDaProposta(proposta.descontoValor)}`,
            temInstalacao && `Produtos: ${formatarMoedaDaProposta(proposta.totalProdutos)}`,
            temInstalacao && `Instalação (paga direto ao instalador): ${formatarMoedaDaProposta(proposta.totalInstalacao)}`,
            `*Total: ${formatarMoedaDaProposta(proposta.totalGeral)}*`
        ],
        [
            pagamento && `Pagamento: ${pagamento}`,
            proposta.prazoEntrega && `Prazo de entrega: ${proposta.prazoEntrega}`,
            !proposta.ehPedido && proposta.validade && `Validade: ${proposta.validade}`
        ],
        ['Qualquer dúvida, é só me chamar.', EMPRESA.responsavel, EMPRESA.nome]
    ];

    return blocos
        .map(linhas => linhas.filter(Boolean).join('\n'))
        .filter(Boolean)
        .join('\n\n');
}

export function montarMensagemDoCliente(proposta) {
    const completa = escreverMensagem(proposta, [
        ...proposta.produtos.map(({ titulo, total }) => `- ${titulo}: ${formatarMoedaDaProposta(total)}`),
        proposta.totalAvulsos !== null && `- Itens avulsos: ${formatarMoedaDaProposta(proposta.totalAvulsos)}`
    ]);
    if (gerarLinkDeEnvio('', completa).length <= TAMANHO_MAXIMO_LINK) return completa;

    const quantidade = proposta.produtos.length + (proposta.totalAvulsos !== null ? 1 : 0);
    return escreverMensagem(proposta, [`${quantidade} produtos, com a lista completa no PDF.`]);
}

export function gerarLinkDeEnvio(celular, mensagem) {
    // Sem celular válido, o WhatsApp abre a lista de contatos para escolher quem recebe.
    return `${gerarLinkWhatsApp(celular) || 'https://wa.me/'}?text=${encodeURIComponent(mensagem)}`;
}

export function nomearArquivoDaProposta(proposta) {
    const cliente = (proposta.cliente || 'Cliente').replace(/[\/\\?%*:|"<>.]/g, '-').slice(0, 60).trim();
    const data = (proposta.data || 'sem-data').replace(/\//g, '-');
    return `${proposta.ehPedido ? 'Pedido' : 'Orcamento'}_${proposta.id}_${cliente}_${data}.pdf`;
}
