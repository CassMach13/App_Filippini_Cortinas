// Regras puras das composições: a base guarda só os itens de uma cortina, na ordem em que são lançados.
// Quantidade, medidas, preço e observações nunca entram na base: dependem de cada orçamento.

import { normalizarTextoBusca } from './quote-entry-domain.js';
import { normalizarUnidadeMedida, validarParametrosItem } from './pricing-domain.js';

export const TAMANHO_MAXIMO_NOME_COMPOSICAO = 80;

export function montarComposicao(nome, itens, atualizadoEm = new Date().toISOString()) {
    const nomeLimpo = String(nome ?? '').replace(/\s+/g, ' ').trim();
    if (!nomeLimpo) return { erro: 'Dê um nome para a composição.' };
    if (nomeLimpo.length > TAMANHO_MAXIMO_NOME_COMPOSICAO) {
        return { erro: `O nome da composição pode ter no máximo ${TAMANHO_MAXIMO_NOME_COMPOSICAO} caracteres.` };
    }

    // O mesmo produto pode aparecer mais de uma vez (dois varões, por exemplo): as repetições ficam.
    const itensDaBase = (itens || [])
        .filter(item => item?.codigo)
        // A descrição só identifica o item na tela caso o produto saia do catálogo.
        .map(item => ({ codigo: item.codigo, descricao: item.descricao || '' }));
    if (itensDaBase.length === 0) return { erro: 'Lance os itens da cortina antes de salvar a composição.' };

    return { composicao: { nome: nomeLimpo, itens: itensDaBase, atualizadoEm } };
}

export function encontrarComposicaoPorNome(composicoes, nome) {
    // "Wave com Forro" e "wave  com forro" são a mesma composição.
    const procurado = normalizarTextoBusca(nome);
    if (!procurado) return null;
    return (composicoes || []).find(composicao => normalizarTextoBusca(composicao.nome) === procurado) || null;
}

export function ordenarComposicoes(composicoes) {
    return [...(composicoes || [])].sort((a, b) => String(a.nome || '')
        .localeCompare(String(b.nome || ''), 'pt-BR', { numeric: true, sensitivity: 'base' }));
}

export function criarLinhasDaComposicao(composicao, produtos) {
    // Preço, cor e unidade vêm sempre do catálogo atual. Produto inativo ou excluído não some: a linha
    // aparece sem produto, para o usuário trocar ou tirar.
    return (composicao?.itens || []).map(({ codigo, descricao }) => ({
        codigo,
        descricao,
        produto: (produtos || []).find(produto => produto.codigo === codigo && produto.status === 'Ativo') || null
    }));
}

export function camposDaLinha(produto) {
    if (!produto) return [];
    return normalizarUnidadeMedida(produto.unidadeMedida) === 'MetroQuadrado'
        ? ['largura', 'altura', 'quantidade']
        : ['quantidade'];
}

export function localizarPendencias(linhas) {
    // Devolve, na ordem da tela, o primeiro problema de cada linha. Nada é gravado enquanto houver um.
    return (linhas || []).flatMap(({ produto, quantidade, largura, altura }, indice) => {
        if (!produto) return [{ indice, campo: 'produto', motivo: 'fora do catálogo' }];
        if (!validarParametrosItem(produto, quantidade, largura, altura)) return [];
        const valores = { quantidade, largura, altura };
        const campo = camposDaLinha(produto).find(nome => !(Number(valores[nome]) > 0)) || 'quantidade';
        return [{ indice, campo, motivo: 'sem medida' }];
    });
}

export function descreverPendencias(pendencias) {
    const foraDoCatalogo = pendencias.filter(({ campo }) => campo === 'produto').length;
    const semMedida = pendencias.length - foraDoCatalogo;
    const partes = [];
    if (semMedida > 0) partes.push(semMedida === 1 ? '1 item sem quantidade ou medida' : `${semMedida} itens sem quantidade ou medida`);
    if (foraDoCatalogo > 0) partes.push(foraDoCatalogo === 1 ? '1 item fora do catálogo' : `${foraDoCatalogo} itens fora do catálogo`);
    return partes.length === 0 ? '' : `Falta resolver: ${partes.join(' e ')}. Preencha, troque ou tire o item desta cortina.`;
}
