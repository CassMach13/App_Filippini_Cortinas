import test from 'node:test';
import assert from 'node:assert/strict';
import { STATUS_DOCUMENTO, criarOrcamentoDuplicado, criarSnapshotPedido } from '../order-domain.js';
import { TAMANHO_MAXIMO_LINK, gerarLinkDeEnvio } from '../proposal-domain.js';
import { desenharServico } from '../proposal-pdf.js';
import {
    descreverBloqueioDeServico,
    descreverMedida,
    montarMensagemDoServico,
    montarServico,
    nomearArquivoDoServico,
    obterContatosDoPedido
} from '../work-order-domain.js';

function criarItem(dados = {}) {
    return {
        id: 'i1', ambiente: 'Sala', codigo: 'VOIL-01', descricao: 'Voil Shantung larg. 3,00m', cor: 'Branco',
        fornecedor: 'FORNECEDOR SECRETO', categoria: 'Tecido', unidadeMedida: 'Metro Linear', quantidade: 7.5, largura: null, altura: 3,
        quantidadeCompra: 7.5, precoCompraUnitario: 37.77, custoReal: 283.28, precoUnitarioBase: 113.31, precoTotalSemComissao: 849.83,
        precoUnitario: 125.9, precoTotal: 944.25, observacoes: '', ...dados
    };
}

function criarPedido({ infoGerais = {}, produtosAcabados, itens, depois = {} } = {}) {
    const orcamento = {
        id: 'ORC-30',
        statusDocumento: STATUS_DOCUMENTO.ORCAMENTO,
        infoGerais: {
            nomeCliente: 'Ana CLIENTE', enderecoCliente: 'Rua do CLIENTE, 1', celularCliente: '5511987654321',
            nomeComissionado: 'ARQUITETO SECRETO', celularComissionado: '5511911112222', observacaoFollowUp: 'ANOTACAO SECRETA',
            dataOrcamento: '2026-12-23', dataInstalacao: '2027-01-20', observacoesGerais: 'GERAL SECRETA',
            nomeCostureira: 'Maria', celularCostureira: '5511955554444', enderecoCostureira: 'Rua da Costura, 2',
            nomeInstalador: 'João', celularInstalador: '5511933332222', ...infoGerais
        },
        infoComercial: { descontoGlobal: 5, percentualComissao: 10, observacoesComerciais: 'COMERCIAL SECRETA' },
        valoresInstalacao: { Sala: 312.34 },
        produtosAcabados: produtosAcabados || [
            { id: 'p1', nome: 'Cortina Wave', ambiente: 'Sala', observacoes: 'FIXAR na laje\nlevar escada', observacoesCliente: 'RECADO do cliente', itens: [
                criarItem(),
                criarItem({ id: 'i2', codigo: 'SUP-2V', descricao: 'Suporte', cor: 'Não Informada', unidadeMedida: 'Unidade', quantidade: 3, altura: null, observacoes: 'fumê' })
            ] },
            { id: 'p2', nome: 'Rolô', ambiente: 'Quarto', itens: [
                criarItem({ id: 'i3', ambiente: 'Quarto', codigo: 'ROLO-1', descricao: '.', cor: '-', unidadeMedida: 'Metro Quadrado', quantidade: 2, largura: 1.5, altura: 2.205 })
            ] },
            { id: 'p3', nome: 'Visita', ambiente: 'Lavabo', observacoes: 'MEDIR o vão', itens: [] },
            { id: 'p4', nome: 'Vazia', ambiente: 'Copa', itens: [] }
        ],
        itens: itens || [criarItem({ id: 'i4', ambiente: '', codigo: 'AVULSO', descricao: 'Controle', unidadeMedida: 'Unidade', quantidade: 1, altura: null })]
    };
    return {
        ...orcamento,
        statusDocumento: STATUS_DOCUMENTO.PEDIDO,
        pedido: criarSnapshotPedido(orcamento, { confirmadoEm: '2026-12-23T12:00:00.000Z', confirmadoPor: 'u1' }),
        ...depois
    };
}

const PROIBIDO_PARA_TODOS = /SECRET|R\$|comiss|custo|margem|markup|fornecedor|precoTotal|37[.,]77|125[.,]9|944|849|312|911112222|987654321|RECADO/i;

test('instalador recebe cliente, endereço, data, itens e instruções', () => {
    const mensagem = montarMensagemDoServico(montarServico(criarPedido(), 'instalador', { id: 'ORC-30' }));

    assert.equal(mensagem, [
        'Olá, João! Tudo bem?', '',
        'Segue o pedido ORC-30 da Filippini Cortinas para instalação:', '',
        'Cliente: Ana CLIENTE', 'Endereço: Rua do CLIENTE, 1', 'Data da instalação: 20/01/2027', '',
        '*Cortina Wave (Sala)*',
        '- 7,5 m: VOIL-01 Voil Shantung larg. 3,00m, Branco',
        '- 3 un.: SUP-2V Suporte (Obs.: fumê)',
        'Instruções: FIXAR na laje', 'levar escada', '',
        '*Rolô (Quarto)*', '- 2 peças de 1,50 m (largura) x 2,205 m (altura): ROLO-1', '',
        '*Visita (Lavabo)*', 'Instruções: MEDIR o vão', '',
        '*Itens avulsos*', '- 1 un.: AVULSO Controle, Branco', '',
        'Qualquer dúvida, é só me chamar.', 'Marcello Machado', 'Filippini Cortinas'
    ].join('\n'));
});

test('costureira recebe itens, medidas e endereço de entrega, sem cliente nem instruções do instalador', () => {
    const servico = montarServico(criarPedido(), 'costureira', { id: 'ORC-30' });
    const mensagem = montarMensagemDoServico(servico);

    assert.match(mensagem, /^Olá, Maria! Tudo bem\?\n\nSegue o pedido ORC-30 da Filippini Cortinas para costura:\n\nEntrega do material: Rua da Costura, 2\n\n\*Cortina Wave \(Sala\)\*\n- 7,5 m: VOIL-01/);
    assert.deepEqual(servico.grupos.map(({ titulo }) => titulo), ['Cortina Wave (Sala)', 'Rolô (Quarto)', 'Itens avulsos']);
    assert.doesNotMatch(JSON.stringify(servico) + mensagem, /CLIENTE|Ana|João|933332222|FIXAR|MEDIR|20\/01\/2027/);
    assert.equal(nomearArquivoDoServico(servico), 'Costura_ORC-30.pdf');
});

test('nenhum dos dois recebe preço, comissão, custo, fornecedor, telefone do cliente ou anotações', () => {
    for (const tipo of ['costureira', 'instalador']) {
        const servico = montarServico(criarPedido(), tipo, { id: 'ORC-30' });
        assert.doesNotMatch(JSON.stringify(servico) + montarMensagemDoServico(servico) + nomearArquivoDoServico(servico), PROIBIDO_PARA_TODOS, tipo);
    }
});

test('medidas seguem a unidade e a largura do rolo não aparece como altura', () => {
    const medir = dados => descreverMedida(criarItem(dados));
    assert.equal(medir({}), '7,5 m');
    assert.equal(medir({ unidadeMedida: 'ml', quantidade: 1234.5678 }), '1.234,568 m');
    assert.equal(medir({ unidadeMedida: 'MetroQuadrado', quantidade: 1, largura: 1.5, altura: 2 }), '1 peça de 1,50 m (largura) x 2,00 m (altura)');
    assert.equal(medir({ unidadeMedida: 'm²', quantidade: 2, largura: null, altura: null }), '2 peças');
    assert.equal(medir({ unidadeMedida: 'Unidade', quantidade: 3 }), '3 un.');
    assert.equal(medir({ unidadeMedida: 'Par', quantidade: 2 }), '2 Par');
});

test('correções feitas depois da venda valem; o gravado na confirmação só completa o que falta', () => {
    const pedido = criarPedido();
    pedido.infoGerais = { ...pedido.infoGerais, enderecoCliente: 'Rua Corrigida, 9', nomeInstalador: 'Pedro', celularInstalador: '5511900001111', enderecoCostureira: '' };

    const instalador = montarServico(pedido, 'instalador');
    assert.deepEqual([instalador.nome, instalador.celular, instalador.endereco], ['Pedro', '5511900001111', 'Rua Corrigida, 9']);
    assert.equal(montarServico(pedido, 'costureira').endereco, 'Rua da Costura, 2');
});

test('papéis do pedido usam o nome e o endereço atuais, e um endereço apagado não volta ao antigo', () => {
    const pedido = criarPedido();
    const naVenda = {
        cliente: { nome: pedido.pedido.cliente.nome, endereco: pedido.pedido.cliente.endereco },
        costureira: { nome: 'Maria', enderecoEntrega: 'Rua da Costura, 2' }
    };
    assert.ok(naVenda.cliente.nome && naVenda.cliente.endereco);
    assert.deepEqual(obterContatosDoPedido(pedido), naVenda);

    const corrigido = { ...pedido, infoGerais: { ...pedido.infoGerais, nomeCliente: 'Ana Souza', enderecoCliente: ' Rua Corrigida,  9 ', nomeCostureira: 'Joana', enderecoCostureira: 'Rua Nova, 5' } };
    assert.deepEqual(obterContatosDoPedido(corrigido), {
        cliente: { nome: 'Ana Souza', endereco: 'Rua Corrigida, 9' },
        costureira: { nome: 'Joana', enderecoEntrega: 'Rua Nova, 5' }
    });

    const apagado = { ...pedido, infoGerais: { ...pedido.infoGerais, enderecoCliente: '', nomeCostureira: 'Joana', enderecoCostureira: '' } };
    assert.equal(obterContatosDoPedido(apagado).cliente.endereco, '');
    assert.deepEqual(obterContatosDoPedido(apagado).costureira, { nome: 'Joana', enderecoEntrega: '' });

    // Documento sem os campos: vale o que foi gravado na confirmação.
    assert.deepEqual(obterContatosDoPedido({ ...pedido, infoGerais: {} }), naVenda);
    assert.deepEqual(obterContatosDoPedido(null), { cliente: { nome: '', endereco: '' }, costureira: { nome: '', enderecoEntrega: '' } });
});

test('itens vêm do pedido confirmado, e peça em outro ambiente é identificada', () => {
    const cortina = { id: 'p1', nome: 'Cortina', ambiente: 'Sala', itens: [criarItem({ ambiente: 'Varanda', observacoes: 'barra dupla' })] };
    const pedido = criarPedido({ produtosAcabados: [cortina], itens: [criarItem({ id: 'i9', ambiente: 'Copa' })] });
    pedido.produtosAcabados = [{ ...cortina, itens: [criarItem({ codigo: 'ALTERADO' })] }];

    const { grupos } = montarServico(pedido, 'costureira');
    assert.deepEqual(grupos.map(({ titulo }) => titulo), ['Cortina (Sala)', 'Itens avulsos (Copa)']);
    assert.equal(grupos[0].itens[0].codigo, 'VOIL-01');
    assert.equal(grupos[0].itens[0].observacao, 'Ambiente: Varanda. Obs.: barra dupla');
    assert.equal(grupos[1].itens[0].observacao, '');
});

test('envio só é liberado com pedido ativo e com itens', () => {
    const pedido = criarPedido();
    assert.equal(descreverBloqueioDeServico(pedido), '');
    assert.match(descreverBloqueioDeServico(null), /Selecione/);
    assert.match(descreverBloqueioDeServico({ ...pedido, statusDocumento: 'orcamento' }), /Transforme o orçamento em pedido/);
    assert.match(descreverBloqueioDeServico({ ...pedido, statusDocumento: 'perdido' }), /Transforme o orçamento em pedido/);
    assert.match(descreverBloqueioDeServico({ ...pedido, pedido: { ...pedido.pedido, cancelamento: { motivo: 'x' } } }), /cancelado/);
    assert.match(descreverBloqueioDeServico({ ...pedido, pedido: { ...pedido.pedido, itens: [] } }), /não possui itens/);
});

test('mensagem longa encurta por etapas, sempre cabe no link e avisa que a lista está no PDF', () => {
    const cortinas = (quantas, observacoes) => Array.from({ length: quantas }, (_, n) => ({
        id: `p${n}`, nome: 'Cortina', ambiente: `Suíte ${n}`, observacoes,
        itens: Array.from({ length: 6 }, (_, k) => criarItem({ id: `p${n}-${k}`, ambiente: `Suíte ${n}` }))
    }));
    const escrever = (quantas, observacoes) => montarMensagemDoServico(
        montarServico(criarPedido({ produtosAcabados: cortinas(quantas, observacoes), itens: [] }), 'instalador')
    );

    const media = escrever(4, 'laje');
    assert.match(media, /\*Cortina \(Suíte 0\)\*: 6 itens\nInstruções: laje/);
    assert.match(media, /lista completa dos itens está no PDF/);
    const longa = escrever(30, 'laje');
    assert.match(longa, /180 itens, com a lista completa e as instruções no PDF\./);
    assert.match(longa, /Endereço: Rua do CLIENTE, 1/);
    for (const mensagem of [media, longa]) assert.ok(gerarLinkDeEnvio('', mensagem).length <= TAMANHO_MAXIMO_LINK);
});

test('PDF leva o mesmo conteúdo da mensagem e nada proibido', () => {
    for (const tipo of ['costureira', 'instalador']) {
        const escritos = [];
        const doc = {
            internal: { pageSize: { getWidth: () => 210, getHeight: () => 297 } },
            splitTextToSize: texto => String(texto).split('\n'),
            getNumberOfPages: () => 1,
            text: texto => escritos.push(texto),
            setProperties: dados => escritos.push(dados.title),
            autoTable: ({ head, body }) => { escritos.push(head, body); doc.lastAutoTable = { finalY: 50 }; }
        };
        ['setFont', 'setFontSize', 'setTextColor', 'setDrawColor', 'setLineWidth', 'line', 'setFillColor', 'roundedRect', 'addPage']
            .forEach(metodo => { doc[metodo] = () => {}; });
        desenharServico(doc, montarServico(criarPedido(), tipo, { id: 'ORC-30' }));

        const texto = JSON.stringify(escritos);
        for (const trecho of ['Pedido ORC-30', 'Cortina Wave (Sala)', 'VOIL-01', '7,5 m', '1,50 m (largura) x 2,205 m (altura)', 'Obs.: fumê']) assert.ok(texto.includes(trecho), `${tipo}: ${trecho}`);
        assert.doesNotMatch(texto, PROIBIDO_PARA_TODOS, tipo);
        for (const doInstalador of ['Cliente: Ana CLIENTE', 'Endereço: Rua do CLIENTE, 1', '20/01/2027', 'FIXAR na laje', 'levar escada', 'MEDIR o vão']) {
            assert.equal(texto.includes(doInstalador), tipo === 'instalador', `${tipo}: ${doInstalador}`);
        }
    }
});

test('os celulares da equipe não entram no pedido congelado e acompanham a cópia do orçamento', () => {
    const pedido = criarPedido();
    assert.deepEqual(pedido.pedido.costureira, { nome: 'Maria', enderecoEntrega: 'Rua da Costura, 2' });
    assert.doesNotMatch(JSON.stringify(pedido.pedido), /955554444|933332222/);
    const copia = criarOrcamentoDuplicado(pedido, { novoId: 'ORC-31', dataOrcamento: '2026-12-24' });
    assert.deepEqual([copia.infoGerais.celularCostureira, copia.infoGerais.celularInstalador], ['5511955554444', '5511933332222']);
});
