import test from 'node:test';
import assert from 'node:assert/strict';
import { calcularTotaisOrcamento, marcarOrcamentoComoPerdido } from '../order-domain.js';
import {
    TAMANHO_MAXIMO_LINK,
    descreverBloqueioDeEnvio,
    formatarMoedaDaProposta,
    gerarLinkDeEnvio,
    montarMensagemDoCliente,
    montarProposta,
    nomearArquivoDaProposta
} from '../proposal-domain.js';
import { textoParaPdf } from '../proposal-pdf.js';

function criarItem(dados = {}) {
    return {
        id: 'i1', codigo: 'VOIL-01', descricao: 'Voil Shantung', cor: 'Branco', unidadeMedida: 'Metro Linear',
        fornecedor: 'FORNECEDOR SECRETO', quantidade: 2, quantidadeCompra: 2, precoCompra: 37.77,
        precoUnitario: 110, precoTotal: 220, ...dados
    };
}

function criarOrcamento(dados = {}) {
    return {
        id: 'ORC-30',
        statusDocumento: 'orcamento',
        infoGerais: {
            nomeCliente: 'Ana Souza', enderecoCliente: 'Rua A, 1', celularCliente: '5511987654321',
            nomeComissionado: 'ARQUITETO SECRETO', celularComissionado: '5511911112222',
            dataOrcamento: '2026-12-23', prazoValidade: '2027-01-10', prazoEntrega: '30 dias',
            observacaoFollowUp: 'ANOTACAO SECRETA', observacoesGerais: ''
        },
        infoComercial: { condicaoPagamento: '2x sem juros', formaPagamento: 'PIX', descontoGlobal: 5, percentualComissao: 10 },
        valoresInstalacao: { Sala: 300 },
        produtosAcabados: [
            { id: 'p1', nome: 'Cortina Wave', ambiente: 'Sala', observacoes: 'INSTRUCAO DO INSTALADOR', observacoesCliente: 'Barra de 10 cm', itens: [criarItem(), criarItem({ id: 'i2', codigo: 'SUP-2V', descricao: 'Suporte', cor: 'Não Informada', observacoes: 'fumê' })] },
            { id: 'p2', nome: 'Rolô', ambiente: 'Quarto', itens: [criarItem({ id: 'i3' })] }
        ],
        itens: [criarItem({ id: 'i4', codigo: 'AVULSO', precoTotal: 50 })],
        ...dados
    };
}

test('proposta usa os totais oficiais do orçamento', () => {
    const orcamento = criarOrcamento();
    const totais = calcularTotaisOrcamento(orcamento);
    const proposta = montarProposta(orcamento, { id: 'ORC-30' });

    assert.deepEqual(
        [proposta.subtotal, proposta.descontoValor, proposta.totalProdutos, proposta.totalInstalacao, proposta.totalGeral],
        [totais.subtotalProdutos, totais.descontoValor, totais.totalProdutos, totais.totalInstalacao, totais.totalGeral]
    );
    assert.deepEqual(proposta.produtos.map(({ titulo, total }) => [titulo, total]), [['Cortina Wave (Sala)', 440], ['Rolô (Quarto)', 220]]);
    assert.equal(proposta.totalAvulsos, 50);
    assert.equal(proposta.detalhes, null);
});

test('nada interno chega ao cliente, nem no formato detalhado', () => {
    const proposta = montarProposta(criarOrcamento(), { id: 'ORC-30', detalhada: true, mostrarValoresItens: true });
    const texto = JSON.stringify(proposta) + montarMensagemDoCliente(proposta);

    assert.doesNotMatch(texto, /comiss|custo|margem|markup|fornecedor|l[ií]quid|percentualComissao|precoCompra/i);
    assert.doesNotMatch(texto, /SECRET|INSTRUCAO DO INSTALADOR|37[.,]77|911112222/);
});

test('detalhamento segue a escolha de mostrar ou esconder valores por item', () => {
    const [comValores] = montarProposta(criarOrcamento(), { detalhada: true, mostrarValoresItens: true }).detalhes;
    assert.deepEqual(comValores.itens[1], {
        codigo: 'SUP-2V', descricao: 'Suporte - Obs: fumê', cor: '-', unidade: 'Metro Linear', quantidade: 2, total: 220
    });
    assert.equal(comValores.subtotal, 440);

    const semValores = montarProposta(criarOrcamento(), { detalhada: true }).detalhes;
    assert.deepEqual(semValores.map(({ titulo }) => titulo), ['Cortina Wave (Sala)', 'Rolô (Quarto)', 'Itens avulsos']);
    assert.ok(semValores.every(({ subtotal, itens }) => subtotal === null && itens.every(({ total }) => total === null)));
});

test('mensagem do cliente traz produtos, totais e condições', () => {
    assert.equal(montarMensagemDoCliente(montarProposta(criarOrcamento(), { id: 'ORC-30' })), [
        'Olá, Ana Souza! Tudo bem?',
        '',
        'Segue o orçamento ORC-30 da Filippini Cortinas:',
        '',
        '- Cortina Wave (Sala): R$ 440,00',
        '- Rolô (Quarto): R$ 220,00',
        '- Itens avulsos: R$ 50,00',
        '',
        'Subtotal: R$ 710,00',
        'Desconto (5%): R$ 35,50',
        'Produtos: R$ 674,50',
        'Instalação (paga direto ao instalador): R$ 300,00',
        '*Total: R$ 974,50*',
        '',
        'Pagamento: 2x sem juros, PIX',
        'Prazo de entrega: 30 dias',
        'Validade: 10/01/2027',
        '',
        'Qualquer dúvida, é só me chamar.',
        'Marcello Machado',
        'Filippini Cortinas'
    ].join('\n'));
});

test('mensagem omite o que não foi preenchido e não deixa linha vazia sobrando', () => {
    const mensagem = montarMensagemDoCliente(montarProposta(criarOrcamento({
        infoGerais: {}, infoComercial: {}, valoresInstalacao: {}, itens: []
    }), { id: 'ORC-31' }));
    assert.match(mensagem, /^Olá! Tudo bem\?/);
    assert.match(mensagem, /\n\n\*Total: R\$ 660,00\*\n\nQualquer dúvida/);
    assert.doesNotMatch(mensagem, /Desconto|Instalação|Pagamento|Prazo|Validade|undefined|null|\n{3}/);
});

test('pedido confirmado é chamado de pedido e não mostra validade', () => {
    const proposta = montarProposta(criarOrcamento({ statusDocumento: 'pedido', pedido: { confirmadoEm: '2026-12-23T10:00:00.000Z' } }), { id: 'ORC-30' });
    assert.match(montarMensagemDoCliente(proposta), /Segue o pedido ORC-30/);
    assert.doesNotMatch(montarMensagemDoCliente(proposta), /Validade/);
    assert.match(nomearArquivoDaProposta(proposta), /^Pedido_ORC-30_/);
});

test('lista longa demais para o link vira uma linha, sem mudar os totais', () => {
    const produtos = Array.from({ length: 30 }, (_, indice) => ({
        id: `p${indice}`, nome: 'Cortina Wave com forro', ambiente: `Suíte ${indice + 1}`, itens: [criarItem({ id: `i${indice}` })]
    }));
    const proposta = montarProposta(criarOrcamento({ produtosAcabados: produtos }), { id: 'ORC-30' });
    const mensagem = montarMensagemDoCliente(proposta);
    assert.match(mensagem, /\n31 produtos, com a lista completa no PDF\.\n/);
    assert.ok(mensagem.includes(`*Total: ${formatarMoedaDaProposta(proposta.totalGeral)}*`));
    assert.ok(gerarLinkDeEnvio('11987654321', mensagem).length <= TAMANHO_MAXIMO_LINK);
});

test('link de envio usa o endereço oficial e preserva o texto', () => {
    const mensagem = 'Olá, João & Cia! 100% #1\n*Total: R$ 1,00* + frete?';
    const comCelular = new URL(gerarLinkDeEnvio('(11) 98765-4321', mensagem));
    assert.equal(comCelular.origin + comCelular.pathname, 'https://wa.me/5511987654321');
    assert.equal(comCelular.searchParams.get('text'), mensagem);

    // Sem celular válido, o WhatsApp pede para escolher o contato.
    ['', null, '123'].forEach(celular => {
        const link = new URL(gerarLinkDeEnvio(celular, mensagem));
        assert.equal(link.origin + link.pathname, 'https://wa.me/');
        assert.equal(link.searchParams.get('text'), mensagem);
    });
});

test('envio é bloqueado sem itens, perdido ou cancelado', () => {
    assert.equal(descreverBloqueioDeEnvio(criarOrcamento()), '');
    assert.match(descreverBloqueioDeEnvio(undefined), /Selecione/);
    assert.match(descreverBloqueioDeEnvio(criarOrcamento({ itens: [], produtosAcabados: [] })), /pelo menos um item/);
    assert.match(descreverBloqueioDeEnvio(marcarOrcamentoComoPerdido(criarOrcamento())), /Reabra/);
    assert.match(descreverBloqueioDeEnvio(criarOrcamento({
        statusDocumento: 'pedido', pedido: { confirmadoEm: '2026-12-23T09:00:00.000Z', cancelamento: { motivo: 'x', canceladoEm: '2026-12-23T10:00:00.000Z' } }
    })), /cancelado/);
});

test('nome do arquivo não leva caracteres proibidos', () => {
    const nomear = info => nomearArquivoDaProposta(montarProposta(criarOrcamento({ infoGerais: info }), { id: 'ORC-30' }));
    assert.equal(nomear({ nomeCliente: 'Ana/Bia: "Souza"?', dataOrcamento: '2026-12-23' }), 'Orcamento_ORC-30_Ana-Bia- -Souza--_23-12-2026.pdf');
    assert.equal(nomear({}), 'Orcamento_ORC-30_Cliente_sem-data.pdf');
});

test('texto do PDF mantém acentos e retira o que a fonte não desenha', () => {
    assert.equal(textoParaPdf('Confecção “à mão” – 2,5 m² • R$\u00a010,00'), 'Confecção “à mão” – 2,5 m² • R$ 10,00');
    assert.equal(textoParaPdf('Conferido no local 😀.\r\nObrigado!'), 'Conferido no local.\nObrigado!');
    assert.equal(textoParaPdf('Sa\u0303o Joa\u0303o'), 'São João'); // Acento digitado separado da letra
    assert.equal(textoParaPdf(null), '');
});
