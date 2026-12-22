import assert from 'node:assert/strict';
import test from 'node:test';

import {
    LIMITE_SUGESTOES_PRODUTO,
    buscarProdutosParaItem,
    normalizarTextoBusca,
    ordenarIdsPorMaisRecente,
    produtoCorrespondeABusca
} from '../quote-entry-domain.js';

const produto = (codigo, descricao, extras = {}) => ({
    codigo, descricao, cor: '-', fornecedor: 'Fornecedor A', categoria: 'Acessórios', status: 'Ativo', ...extras
});

const catalogo = [
    produto('FORRO-02', 'Tergal verão off white'),
    produto('VOIL-010', 'Voil Shantung larg. 3,00m', { cor: 'Linho', categoria: 'Tecido' }),
    produto('VOIL-01', 'Voil Shantung larg. 3,00m', { cor: 'Branco', categoria: 'Tecido' }),
    produto('CONF-3', 'Confecção com forro por ml do vão', { categoria: 'Confecção' }),
    produto('VOIL-99', 'Voil fora de linha', { cor: 'Branco', status: 'Inativo' })
];
const codigos = termo => buscarProdutosParaItem(catalogo, termo).sugestoes.map(item => item.codigo);

test('busca ignora acentos, maiúsculas e espaços repetidos', () => {
    assert.equal(normalizarTextoBusca('  Confecção   COM Forro '), 'confeccao com forro');
    assert.deepEqual(codigos('confeccao'), ['CONF-3']);
    assert.deepEqual(codigos('VERAO'), ['FORRO-02']);
    assert.deepEqual(codigos('Verão'), ['FORRO-02']);
});

test('busca aceita várias palavras em qualquer ordem e em campos diferentes', () => {
    assert.deepEqual(codigos('voil branco'), ['VOIL-01']);
    assert.deepEqual(codigos('branco voil'), ['VOIL-01']);
    assert.deepEqual(codigos('voil azul'), []);
});

test('código idêntico vem antes dos que só começam com o texto', () => {
    // No catálogo, VOIL-010 aparece antes de VOIL-01; Enter precisa escolher o código digitado.
    assert.deepEqual(codigos('VOIL-01'), ['VOIL-01', 'VOIL-010']);
    assert.deepEqual(codigos('voil-01'), ['VOIL-01', 'VOIL-010']);
});

test('sugestões trazem só produtos ativos e informam o total encontrado', () => {
    assert.ok(!codigos('voil').includes('VOIL-99'));
    // A lista de preços usa a mesma comparação, mas também mostra inativos.
    assert.equal(produtoCorrespondeABusca(catalogo[4], 'voil branco'), true);

    const muitos = Array.from({ length: 25 }, (_, indice) => produto(`P-${indice}`, 'Suporte'));
    const { total, sugestoes } = buscarProdutosParaItem(muitos, 'suporte');
    assert.equal(total, 25);
    assert.equal(sugestoes.length, LIMITE_SUGESTOES_PRODUTO);
    assert.deepEqual(sugestoes.map(item => item.codigo), muitos.slice(0, 10).map(item => item.codigo));
});

test('busca vazia corresponde a tudo e campos ausentes não quebram a comparação', () => {
    assert.equal(produtoCorrespondeABusca({ codigo: 'X-1' }, ''), true);
    assert.equal(produtoCorrespondeABusca({ codigo: 'X-1' }, 'undefined'), false);
    assert.equal(produtoCorrespondeABusca({}, 'x'), false);
    assert.deepEqual(buscarProdutosParaItem(undefined, 'x'), { total: 0, sugestoes: [] });
});

test('busca não altera o catálogo recebido', () => {
    const congelado = Object.freeze(catalogo.map(item => Object.freeze({ ...item })));
    assert.doesNotThrow(() => buscarProdutosParaItem(congelado, 'voil'));
});

test('orçamentos aparecem do mais recente para o mais antigo, pela ordem numérica', () => {
    const ids = Object.freeze(['ORC-01', 'ORC-100', 'ORC-11', 'ORC-09', 'ORC-10']);
    assert.deepEqual(ordenarIdsPorMaisRecente(ids), ['ORC-100', 'ORC-11', 'ORC-10', 'ORC-09', 'ORC-01']);
    assert.deepEqual(ordenarIdsPorMaisRecente(undefined), []);
});
