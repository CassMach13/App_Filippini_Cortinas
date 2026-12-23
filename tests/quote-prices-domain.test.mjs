import test from 'node:test';
import assert from 'node:assert/strict';
import { STATUS_DOCUMENTO, alterarPercentualComissao, calcularTotaisOrcamento } from '../order-domain.js';
import { calcularDetalhesItem } from '../pricing-domain.js';
import {
    SITUACAO_PRECO,
    atualizarPrecosDoOrcamento,
    calcularTotalComPrecosAtuais,
    compararItemComCadastro,
    compararOrcamentoComCadastro,
    criarProdutoOrcado,
    itemUsaCodigo,
    medidasMudaram
} from '../quote-prices-domain.js';

const VOIL = { codigo: 'VOIL-01', descricao: 'Voil', cor: 'Branco', categoria: 'Tecido', fornecedor: 'Forn', unidadeMedida: 'Metro Linear', alturaPadrao: 3, precoCompra: 20, markup: 3, status: 'Ativo' };
const ROLO = { codigo: 'ROLO-1', descricao: 'Rolô', cor: 'Bege', categoria: 'Persiana', fornecedor: 'Forn', unidadeMedida: 'Metro Quadrado', precoCompra: 180, markup: 2, status: 'Ativo' };
const SUPORTE = { codigo: 'SUP-2V', descricao: 'Suporte', cor: '-', categoria: 'Acessórios', fornecedor: 'Forn', unidadeMedida: 'Unidade', precoCompra: 16, markup: 2, status: 'Ativo' };

function lancar(produto, id, { quantidade = 1, largura = 0, altura = 0, percentual = 0 } = {}) {
    const d = calcularDetalhesItem(produto, quantidade, largura, altura, percentual);
    return {
        id, ambiente: 'Sala', codigo: produto.codigo, descricao: produto.descricao, cor: produto.cor, categoria: produto.categoria,
        fornecedor: produto.fornecedor, unidadeMedida: produto.unidadeMedida, quantidade, largura: d.larguraSalva, altura: d.alturaSalva,
        precoUnitarioBase: d.precoUnitarioBase, precoTotalSemComissao: d.precoTotalSemComissao, precoUnitario: d.precoUnitario,
        precoTotal: d.precoTotal, custoReal: d.custoReal, quantidadeCompra: d.quantidadeCompra, precoCompraUnitario: produto.precoCompra,
        observacoes: `obs ${id}`
    };
}

function criarOrcamento({ percentual = 0, desconto = 0 } = {}) {
    return {
        id: 'ORC-10',
        statusDocumento: STATUS_DOCUMENTO.ORCAMENTO,
        infoGerais: { nomeCliente: 'Ana' },
        infoComercial: { percentualComissao: percentual, descontoGlobal: desconto },
        valoresInstalacao: { Sala: 100 },
        produtosAcabados: [{ id: 'p1', nome: 'Cortina', ambiente: 'Sala', itens: [
            lancar(VOIL, 'a', { quantidade: 7.5, percentual }),
            lancar(SUPORTE, 'b', { quantidade: 3, percentual })
        ] }],
        itens: [lancar(ROLO, 'c', { quantidade: 2, largura: 1.5, altura: 2, percentual })]
    };
}

const reajustado = (produto, dados) => ({ ...produto, ...dados });
const chavesDe = linhas => linhas.map(({ chave }) => chave);

test('editar com o preço orçado recalcula pela quantidade nova sem usar o cadastro', () => {
    for (const percentual of [0, 7.5, 10]) {
        for (const [produto, antes, depois] of [
            [VOIL, { quantidade: 7.5 }, { quantidade: 9.25 }],
            [ROLO, { quantidade: 2, largura: 1.5, altura: 2 }, { quantidade: 1, largura: 1.8, altura: 2.2 }],
            [SUPORTE, { quantidade: 3 }, { quantidade: 5 }]
        ]) {
            const item = lancar(produto, 'x', { ...antes, percentual });
            const detalhes = calcularDetalhesItem(criarProdutoOrcado(item, percentual), depois.quantidade, depois.largura, depois.altura, percentual);
            // O mesmo resultado de ter lançado a quantidade nova no dia do orçamento.
            assert.deepEqual(detalhes, calcularDetalhesItem(produto, depois.quantidade, depois.largura, depois.altura, percentual));
        }
    }
});

test('item antigo de arquiteto mantém o preço sem comissão recuperado do próprio item', () => {
    const antigo = { id: 'v', codigo: 'VOIL-01', unidadeMedida: 'Metro Linear', quantidade: 2, altura: 3, quantidadeCompra: 2,
        precoUnitario: 66, precoTotal: 132, valorComissao: 12, precoCompraUnitario: 20, custoReal: 40 };
    const produto = criarProdutoOrcado(antigo, 10);
    assert.equal(produto.precoUnitarioBase, 60);
    assert.equal(calcularDetalhesItem(produto, 4, 0, 0, 10).precoTotal, 264);
    assert.equal(compararItemComCadastro(antigo, [VOIL], 10).situacao, SITUACAO_PRECO.IGUAL);
});

test('reconhece o mesmo código e só as medidas que contam para a unidade', () => {
    const item = lancar(VOIL, 'a', { quantidade: 2 });
    assert.ok(itemUsaCodigo(item, ' voil-01 '));
    assert.ok(!itemUsaCodigo(item, 'VOIL-010'));
    assert.ok(!itemUsaCodigo(null, ''));
    assert.ok(!medidasMudaram(item, { quantidade: 2, largura: 9, altura: 9 }));
    assert.ok(medidasMudaram(item, { quantidade: 2.001, largura: 0, altura: 0 }));
    const rolo = lancar(ROLO, 'c', { quantidade: 1, largura: 1.5, altura: 2 });
    assert.ok(!medidasMudaram(rolo, { quantidade: 1, largura: 1.5, altura: 2 }));
    assert.ok(medidasMudaram(rolo, { quantidade: 1, largura: 1.6, altura: 2 }));
    assert.ok(medidasMudaram(rolo, { quantidade: 1, largura: 1.5, altura: 2.1 }));
});

test('compara o orçamento na ordem da tela e separa o que mudou, o que é igual e o que não tem preço', () => {
    const orcamento = criarOrcamento();
    const { mudaram, iguais, semComparacao } = compararOrcamentoComCadastro(orcamento, [reajustado(VOIL, { precoCompra: 30 }), SUPORTE]);
    assert.deepEqual(mudaram.map(({ codigo, local, orcado, atual }) => ({ codigo, local, orcado, atual })), [
        { codigo: 'VOIL-01', local: 'Cortina – Sala', orcado: { unitario: 60, total: 450 }, atual: { unitario: 90, total: 675 } }
    ]);
    assert.deepEqual(iguais.map(({ codigo }) => codigo), ['SUP-2V']);
    assert.deepEqual(semComparacao.map(({ codigo, situacao, local }) => [codigo, situacao, local]), [['ROLO-1', SITUACAO_PRECO.FORA_DO_CADASTRO, 'Sala']]);
});

test('produto fora do cadastro, inativo, sem preço ou com outra unidade nunca muda o item', () => {
    const item = lancar(VOIL, 'a', { quantidade: 2 });
    for (const [produtos, situacao] of [
        [[], SITUACAO_PRECO.FORA_DO_CADASTRO],
        [[reajustado(VOIL, { precoCompra: 30, status: 'Inativo' })], SITUACAO_PRECO.INATIVO],
        [[reajustado(VOIL, { precoCompra: 0 })], SITUACAO_PRECO.SEM_PRECO],
        [[reajustado(VOIL, { precoCompra: 30, unidadeMedida: 'Unidade' })], SITUACAO_PRECO.UNIDADE_MUDOU]
    ]) {
        const comparacao = compararItemComCadastro(item, produtos);
        assert.equal(comparacao.situacao, situacao);
        assert.equal(comparacao.precos, null);
        const orcamento = { ...criarOrcamento(), produtosAcabados: [], itens: [item] };
        assert.deepEqual(atualizarPrecosDoOrcamento(orcamento, produtos, ['avulso|a']), orcamento);
    }
    // Com código repetido no cadastro, vale o produto ativo.
    const repetido = [reajustado(VOIL, { status: 'Inativo', precoCompra: 99 }), reajustado(VOIL, { precoCompra: 30 })];
    assert.equal(compararItemComCadastro(item, repetido).atual.unitario, 90);
});

test('atualiza só os itens escolhidos, com o mesmo valor de um item lançado hoje', () => {
    const percentual = 7.5;
    const orcamento = criarOrcamento({ percentual, desconto: 5 });
    const original = structuredClone(orcamento);
    const produtos = [reajustado(VOIL, { precoCompra: 23.33, markup: 3.1, descricao: 'Nome novo', alturaPadrao: 2.8 }), reajustado(SUPORTE, { precoCompra: 20 }), reajustado(ROLO, { precoCompra: 200 })];
    const { mudaram } = compararOrcamentoComCadastro(orcamento, produtos);
    assert.deepEqual(chavesDe(mudaram), ['p1|a', 'p1|b', 'avulso|c']);

    const atualizado = atualizarPrecosDoOrcamento(orcamento, produtos, ['p1|a', 'avulso|c']);
    assert.deepEqual(orcamento, original, 'o orçamento recebido não pode ser alterado');
    const [voil, suporte] = atualizado.produtosAcabados[0].itens;
    assert.deepEqual(suporte, original.produtosAcabados[0].itens[1], 'item desmarcado fica intacto');

    const esperado = lancar(produtos[0], 'a', { quantidade: 7.5, percentual });
    assert.deepEqual(voil, { ...esperado, descricao: 'Voil', altura: 3 }, 'só preço e custo mudam');
    assert.deepEqual(atualizado.itens[0], lancar(produtos[2], 'c', { quantidade: 2, largura: 1.5, altura: 2, percentual }));
    assert.deepEqual({ ...atualizado, itens: 0, produtosAcabados: 0 }, { ...original, itens: 0, produtosAcabados: 0 });

    // Depois de atualizar, não sobra diferença nos itens escolhidos, e repetir não muda mais nada.
    assert.deepEqual(chavesDe(compararOrcamentoComCadastro(atualizado, produtos).mudaram), ['p1|b']);
    assert.deepEqual(atualizarPrecosDoOrcamento(atualizado, produtos, ['p1|a', 'avulso|c']), atualizado);
});

test('o total previsto na janela é o total do orçamento depois de atualizar', () => {
    const orcamento = criarOrcamento({ percentual: 10, desconto: 5 });
    const produtos = [reajustado(VOIL, { precoCompra: 23.33 }), SUPORTE, ROLO];
    const chaves = chavesDe(compararOrcamentoComCadastro(orcamento, produtos).mudaram);
    const total = calcularTotalComPrecosAtuais(orcamento, produtos, chaves);
    assert.equal(total.orcado, calcularTotaisOrcamento(orcamento).totalGeral);
    assert.equal(total.atual, calcularTotaisOrcamento(atualizarPrecosDoOrcamento(orcamento, produtos, chaves)).totalGeral);
    assert.equal(total.diferenca, Math.round((total.atual - total.orcado) * 100) / 100);
    assert.ok(total.diferenca > 0);
    assert.equal(calcularTotalComPrecosAtuais(orcamento, produtos, []).diferenca, 0);
});

test('mudança só no preço de compra atualiza o custo e não toca no preço do cliente', () => {
    const orcamento = criarOrcamento({ percentual: 10 });
    const produtos = [reajustado(VOIL, { precoCompra: 30, markup: 2 }), SUPORTE, ROLO];
    const { mudaram } = compararOrcamentoComCadastro(orcamento, produtos);
    assert.equal(mudaram.length, 1);
    assert.equal(mudaram[0].soCustoMudou, true);
    assert.deepEqual(mudaram[0].atual, mudaram[0].orcado);
    const [voil] = atualizarPrecosDoOrcamento(orcamento, produtos, ['p1|a']).produtosAcabados[0].itens;
    assert.deepEqual(voil, { ...orcamento.produtosAcabados[0].itens[0], precoCompraUnitario: 30, custoReal: 225 });
});

test('mudar a comissão não aparece como reajuste do cadastro', () => {
    const orcamento = alterarPercentualComissao(criarOrcamento(), 12.5);
    const { mudaram, iguais } = compararOrcamentoComCadastro(orcamento, [VOIL, SUPORTE, ROLO]);
    assert.equal(mudaram.length, 0);
    assert.equal(iguais.length, 3);
});

test('pedido confirmado e orçamento perdido nunca têm o preço atualizado', () => {
    const produtos = [reajustado(VOIL, { precoCompra: 30 })];
    const pedido = { ...criarOrcamento(), statusDocumento: STATUS_DOCUMENTO.PEDIDO, pedido: { confirmadoEm: '2026-12-23T12:00:00.000Z' } };
    const perdido = { ...criarOrcamento(), statusDocumento: STATUS_DOCUMENTO.PERDIDO };
    assert.throws(() => atualizarPrecosDoOrcamento(pedido, produtos, ['p1|a']), /mantêm os preços/);
    assert.throws(() => atualizarPrecosDoOrcamento(perdido, produtos, ['p1|a']), /Reabra/);
});
