import assert from 'node:assert/strict';
import test from 'node:test';

import {
    TAMANHO_MAXIMO_NOME_COMPOSICAO,
    camposDaLinha,
    criarLinhasDaComposicao,
    descreverPendencias,
    encontrarComposicaoPorNome,
    localizarPendencias,
    montarComposicao,
    ordenarComposicoes
} from '../compositions-domain.js';

const voil = { codigo: 'VOIL-01', descricao: 'Voil', unidadeMedida: 'Metro Linear', status: 'Ativo' };
const varao = { codigo: 'VARAO-30', descricao: 'Varão', unidadeMedida: 'Metro Linear', status: 'Ativo' };
const rolo = { codigo: 'ROLO-1', descricao: 'Rolô', unidadeMedida: 'Metro Quadrado', status: 'Ativo' };
const AGORA = '2026-12-22T23:00:00.000Z';

test('a base guarda só os itens, na ordem e com as repetições', () => {
    const itens = [
        { id: 'item-1', codigo: 'VOIL-01', descricao: 'Voil', quantidade: 7.5, precoTotal: 450, ambiente: 'Sala', observacoes: 'barra dupla' },
        { id: 'item-2', codigo: 'VARAO-30', descricao: 'Varão', quantidade: 2.63, precoTotal: 90, custoReal: 45 },
        { id: 'item-3', codigo: 'VARAO-30', descricao: 'Varão', quantidade: 2.63, precoTotal: 90 }
    ];
    assert.deepEqual(montarComposicao('  Wave   com forro ', itens, AGORA), {
        composicao: {
            nome: 'Wave com forro',
            itens: [
                { codigo: 'VOIL-01', descricao: 'Voil' },
                { codigo: 'VARAO-30', descricao: 'Varão' },
                { codigo: 'VARAO-30', descricao: 'Varão' }
            ],
            atualizadoEm: AGORA
        }
    });
});

test('composição sem nome, com nome longo demais ou sem itens é recusada', () => {
    assert.match(montarComposicao('   ', [voil]).erro, /nome/);
    assert.match(montarComposicao('a'.repeat(TAMANHO_MAXIMO_NOME_COMPOSICAO + 1), [voil]).erro, /80 caracteres/);
    assert.equal(montarComposicao('a'.repeat(TAMANHO_MAXIMO_NOME_COMPOSICAO), [voil]).erro, undefined);
    assert.match(montarComposicao('Wave', []).erro, /itens/);
    assert.match(montarComposicao('Wave', undefined).erro, /itens/);
});

test('o nome identifica a composição sem diferenciar acento, maiúscula ou espaço', () => {
    const composicoes = [{ id: 'a', nome: 'Rolô Tela' }, { id: 'b', nome: 'Wave com Forro' }];
    assert.equal(encontrarComposicaoPorNome(composicoes, ' wave  com forro')?.id, 'b');
    assert.equal(encontrarComposicaoPorNome(composicoes, 'ROLO TELA')?.id, 'a');
    assert.equal(encontrarComposicaoPorNome(composicoes, 'Wave'), null);
    assert.equal(encontrarComposicaoPorNome(composicoes, ''), null);
});

test('composições aparecem em ordem alfabética, sem alterar a lista original', () => {
    const composicoes = [{ nome: 'wave 10' }, { nome: 'Wave 2' }, { nome: 'Árabe' }];
    assert.deepEqual(ordenarComposicoes(composicoes).map(({ nome }) => nome), ['Árabe', 'Wave 2', 'wave 10']);
    assert.equal(composicoes[0].nome, 'wave 10');
});

test('as linhas usam o catálogo atual e não escondem produto inativo ou excluído', () => {
    const { composicao } = montarComposicao('Wave', [voil, varao, rolo], AGORA);
    const linhas = criarLinhasDaComposicao(composicao, [{ ...voil, precoCompra: 99 }, { ...varao, status: 'Inativo' }]);
    assert.equal(linhas[0].produto.precoCompra, 99);
    assert.deepEqual(linhas.slice(1), [
        { codigo: 'VARAO-30', descricao: 'Varão', produto: null },
        { codigo: 'ROLO-1', descricao: 'Rolô', produto: null }
    ]);
});

test('persiana por m² pede largura, altura e quantidade; os demais, só quantidade', () => {
    assert.deepEqual(camposDaLinha(rolo), ['largura', 'altura', 'quantidade']);
    assert.deepEqual(camposDaLinha(voil), ['quantidade']);
    assert.deepEqual(camposDaLinha(null), []);
});

test('item sem quantidade, sem medida ou fora do catálogo impede o lançamento', () => {
    const linhas = [
        { produto: voil, quantidade: 7.5 },
        { produto: varao, quantidade: NaN },
        { produto: rolo, quantidade: 1, largura: 2, altura: NaN },
        { produto: null },
        { produto: voil, quantidade: 0 },
        { produto: voil, quantidade: -2 },
        { produto: rolo, quantidade: 1, largura: 2, altura: 1.5 }
    ];
    assert.deepEqual(localizarPendencias(linhas).map(({ indice, campo }) => [indice, campo]), [
        [1, 'quantidade'], [2, 'altura'], [3, 'produto'], [4, 'quantidade'], [5, 'quantidade']
    ]);
    assert.deepEqual(localizarPendencias([linhas[0], linhas[6]]), []);
});

test('o aviso conta o que falta', () => {
    const semMedida = { indice: 0, campo: 'quantidade' };
    const fora = { indice: 1, campo: 'produto' };
    assert.equal(descreverPendencias([]), '');
    assert.match(descreverPendencias([semMedida]), /1 item sem quantidade/);
    assert.match(descreverPendencias([semMedida, semMedida, fora]), /2 itens sem quantidade ou medida e 1 item fora do catálogo/);
});
