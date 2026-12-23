// Regras puras do preço segurado: o item lançado guarda o preço do dia em que foi orçado. Mudanças no
// cadastro só chegam a ele quando o usuário pede, item por item, e nunca depois de virar pedido.

import {
    STATUS_DOCUMENTO,
    calcularPrecoCompraUnitarioDoItem,
    calcularTotaisOrcamento,
    obterPercentualComissao,
    obterPrecosBaseDoItem,
    obterStatusComercial
} from './order-domain.js';
import {
    arredondamentoFinanceiro,
    calcularDetalhesItem,
    calcularPrecoFinal,
    converterValorParaCentavos,
    normalizarUnidadeMedida
} from './pricing-domain.js';

export const SITUACAO_PRECO = Object.freeze({
    IGUAL: 'igual',
    MUDOU: 'mudou',
    FORA_DO_CADASTRO: 'fora-do-cadastro',
    INATIVO: 'inativo',
    SEM_PRECO: 'sem-preco',
    UNIDADE_MUDOU: 'unidade-mudou'
});

function normalizarCodigo(codigo) {
    return String(codigo ?? '').trim().toUpperCase();
}

export function itemUsaCodigo(item, codigo) {
    return Boolean(item) && normalizarCodigo(item.codigo) === normalizarCodigo(codigo);
}

export function criarProdutoOrcado(item, percentualComissao = 0) {
    // O item no formato de um produto do cadastro, com o preço e o custo do dia do orçamento. Funciona
    // mesmo que o produto tenha sido alterado, inativado ou excluído depois.
    return {
        codigo: item.codigo,
        descricao: item.descricao,
        cor: item.cor,
        categoria: item.categoria,
        fornecedor: item.fornecedor,
        unidadeMedida: item.unidadeMedida,
        alturaPadrao: item.altura ?? null,
        precoCompra: calcularPrecoCompraUnitarioDoItem(item),
        precoUnitarioBase: obterPrecosBaseDoItem(item, percentualComissao).precoUnitarioBase
    };
}

export function medidasMudaram(item, { quantidade, largura, altura }) {
    const diferente = (gravado, novo) => Number(gravado || 0) !== Number(novo || 0);
    if (diferente(item.quantidade, quantidade)) return true;
    return normalizarUnidadeMedida(item.unidadeMedida) === 'MetroQuadrado'
        && (diferente(item.largura, largura) || diferente(item.altura, altura));
}

function encontrarProduto(produtos, codigo) {
    const candidatos = (produtos || []).filter(produto => normalizarCodigo(produto.codigo) === normalizarCodigo(codigo));
    return candidatos.find(({ status }) => status === 'Ativo') || candidatos[0] || null;
}

function descobrirImpedimento(item, produto) {
    if (!produto) return SITUACAO_PRECO.FORA_DO_CADASTRO;
    if (produto.status !== 'Ativo') return SITUACAO_PRECO.INATIVO;
    if (!(calcularPrecoFinal(produto.precoCompra, produto.markup) > 0)) return SITUACAO_PRECO.SEM_PRECO;
    // Um preço por metro não serve para uma quantidade contada em unidades.
    if (normalizarUnidadeMedida(produto.unidadeMedida) !== normalizarUnidadeMedida(item.unidadeMedida)) {
        return SITUACAO_PRECO.UNIDADE_MUDOU;
    }
    return null;
}

export function compararItemComCadastro(item, produtos, percentualComissao = 0) {
    const orcado = { unitario: Number(item.precoUnitario) || 0, total: Number(item.precoTotal) || 0 };
    const produto = encontrarProduto(produtos, item.codigo);
    const impedimento = descobrirImpedimento(item, produto);
    if (impedimento) return { situacao: impedimento, orcado, atual: null, precos: null };

    const detalhes = calcularDetalhesItem(produto, item.quantidade, item.largura, item.altura, percentualComissao);
    // A comparação é sobre o preço sem comissão: assim o arredondamento da comissão não parece reajuste.
    const emCentavos = valor => converterValorParaCentavos(arredondamentoFinanceiro(valor, 2));
    const baseOrcada = obterPrecosBaseDoItem(item, percentualComissao).precoUnitarioBase;
    const vendaMudou = emCentavos(baseOrcada) !== emCentavos(detalhes.precoUnitarioBase);
    const custoMudou = Math.abs(calcularPrecoCompraUnitarioDoItem(item) - Number(produto.precoCompra)) > 0.00005;
    if (!vendaMudou && !custoMudou) return { situacao: SITUACAO_PRECO.IGUAL, orcado, atual: orcado, precos: null };

    return {
        situacao: SITUACAO_PRECO.MUDOU,
        soCustoMudou: !vendaMudou,
        orcado,
        atual: vendaMudou ? { unitario: detalhes.precoUnitario, total: detalhes.precoTotal } : orcado,
        // Descrição, cor, medidas e observações do item ficam como foram orçadas.
        precos: {
            ...(vendaMudou ? {
                precoUnitarioBase: detalhes.precoUnitarioBase,
                precoTotalSemComissao: detalhes.precoTotalSemComissao,
                precoUnitario: detalhes.precoUnitario,
                precoTotal: detalhes.precoTotal
            } : {}),
            quantidadeCompra: detalhes.quantidadeCompra,
            precoCompraUnitario: Number(produto.precoCompra),
            custoReal: detalhes.custoReal
        }
    };
}

function criarChave(item, produtoAcabado) {
    return `${produtoAcabado?.id || 'avulso'}|${item.id}`;
}

function percorrerItens(orcamento, visitar) {
    (orcamento?.produtosAcabados || []).forEach(produto => (produto?.itens || []).forEach(item => visitar(item, produto)));
    (orcamento?.itens || []).forEach(item => visitar(item, null));
}

export function compararOrcamentoComCadastro(orcamento, produtos) {
    // Na ordem da tela: primeiro os produtos acabados, depois os avulsos.
    const percentualComissao = obterPercentualComissao(orcamento);
    const linhas = [];
    percorrerItens(orcamento, (item, produtoAcabado) => {
        linhas.push({
            chave: criarChave(item, produtoAcabado),
            codigo: item.codigo || '',
            descricao: item.descricao || item.codigo || 'Item sem descrição',
            local: [produtoAcabado?.nome, item.ambiente || produtoAcabado?.ambiente].filter(Boolean).join(' – '),
            ...compararItemComCadastro(item, produtos, percentualComissao)
        });
    });

    return {
        mudaram: linhas.filter(({ situacao }) => situacao === SITUACAO_PRECO.MUDOU),
        iguais: linhas.filter(({ situacao }) => situacao === SITUACAO_PRECO.IGUAL),
        semComparacao: linhas.filter(({ precos, situacao }) => !precos && situacao !== SITUACAO_PRECO.IGUAL)
    };
}

export function atualizarPrecosDoOrcamento(orcamento, produtos, chaves) {
    // Devolve uma cópia com o preço atual só nos itens escolhidos; o resto do orçamento não muda.
    const status = obterStatusComercial(orcamento);
    if (status === STATUS_DOCUMENTO.PEDIDO) throw new Error('Pedidos confirmados mantêm os preços da venda.');
    if (status === STATUS_DOCUMENTO.PERDIDO) throw new Error('Reabra a negociação antes de atualizar os preços.');

    const escolhidas = new Set(chaves);
    const percentualComissao = obterPercentualComissao(orcamento);
    const atualizado = structuredClone(orcamento);
    percorrerItens(atualizado, (item, produtoAcabado) => {
        if (!escolhidas.has(criarChave(item, produtoAcabado))) return;
        const { precos, soCustoMudou } = compararItemComCadastro(item, produtos, percentualComissao);
        if (!precos) return;
        Object.assign(item, precos);
        if (!soCustoMudou) removerValoresAntigos(item);
    });
    return atualizado;
}

export function removerValoresAntigos(item) {
    // Valores derivados da regra antiga deixam de valer quando o item é recalculado.
    delete item.valorComissao;
    delete item.margemLiquida;
    delete item.margemPercentual;
}

export function calcularTotalComPrecosAtuais(orcamento, produtos, chaves) {
    const { totalGeral } = calcularTotaisOrcamento(orcamento);
    const { totalGeral: novoTotal } = calcularTotaisOrcamento(atualizarPrecosDoOrcamento(orcamento, produtos, chaves));
    return { orcado: totalGeral, atual: novoTotal, diferenca: arredondamentoFinanceiro(novoTotal - totalGeral, 2) };
}
