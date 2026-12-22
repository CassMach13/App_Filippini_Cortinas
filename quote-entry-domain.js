// Regras puras do lançamento de orçamento: busca de produtos e ordem da lista de orçamentos.

export const LIMITE_SUGESTOES_PRODUTO = 10;

export function normalizarTextoBusca(valor) {
    // Sem acentos, em minúsculas e com espaços únicos: "Confecção", "CONFECCAO" e "confeccao" são iguais.
    return String(valor ?? '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .replace(/\s+/g, ' ')
        .trim();
}

export function produtoCorrespondeABusca(produto, termo) {
    // Todas as palavras precisam aparecer, em qualquer ordem e em qualquer campo: "voil branco"
    // encontra o voil cuja cor é branca, mesmo que a descrição não traga as palavras juntas.
    const palavras = normalizarTextoBusca(termo).split(' ').filter(Boolean);
    if (palavras.length === 0) return true;

    const texto = normalizarTextoBusca(
        [produto?.codigo, produto?.descricao, produto?.cor, produto?.fornecedor, produto?.categoria]
            .filter(Boolean)
            .join(' ')
    );
    return palavras.every(palavra => texto.includes(palavra));
}

function prioridadeDoCodigo(produto, termoNormalizado) {
    const codigo = normalizarTextoBusca(produto.codigo);
    if (codigo === termoNormalizado) return 0;
    return codigo.startsWith(termoNormalizado) ? 1 : 2;
}

export function buscarProdutosParaItem(produtos, termo, limite = LIMITE_SUGESTOES_PRODUTO) {
    // Só produtos ativos. O código idêntico vem primeiro, depois os que começam com o texto digitado;
    // nos demais casos a ordem do catálogo é mantida (a ordenação do JavaScript é estável).
    const termoNormalizado = normalizarTextoBusca(termo);
    const encontrados = (produtos || [])
        .filter(produto => produto?.status === 'Ativo' && produtoCorrespondeABusca(produto, termoNormalizado))
        .sort((a, b) => prioridadeDoCodigo(a, termoNormalizado) - prioridadeDoCodigo(b, termoNormalizado));

    return { total: encontrados.length, sugestoes: encontrados.slice(0, limite) };
}

export function ordenarIdsPorMaisRecente(ids) {
    // O número do orçamento é sequencial, então o maior é o mais recente. A comparação numérica evita
    // que ORC-100 apareça entre ORC-10 e ORC-11.
    return [...(ids || [])].sort((a, b) => String(b).localeCompare(String(a), 'pt-BR', { numeric: true }));
}
