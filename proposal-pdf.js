// Desenha o PDF do cliente, a partir de montarProposta(), e o da costureira e do instalador, a partir de
// montarServico(). Recebe o jsPDF pronto (com o AutoTable aplicado) e não lê a tela, para que o arquivo
// dependa só dos dados do orçamento.
import { EMPRESA, formatarMoedaDaProposta } from './proposal-domain.js';
import { SERVICOS, listarDadosDoServico } from './work-order-domain.js';

const MARGEM = 12;
const RODAPE = 12;
const DOURADO = [212, 175, 55];
const DOURADO_CLARO = [232, 201, 119];
const ESCURO = [44, 44, 44];
const CINZA = [90, 90, 90];
const AREIA = [245, 241, 232];
const LINHA = [215, 215, 215];
const ALTURA_DA_LINHA = 4.4;

// As fontes padrão do PDF cobrem o alfabeto ocidental (Windows-1252). Emojis e outros símbolos sairiam
// como caracteres trocados; é melhor não aparecerem.
const FORA_DO_ALFABETO = /[^\n\x20-\x7E\u00A1-\u00FF\u20AC\u201A\u0192\u201E\u2026\u2020\u2021\u02C6\u2030\u0160\u2039\u0152\u017D\u2018\u2019\u201C\u201D\u2022\u2013\u2014\u02DC\u2122\u0161\u203A\u0153\u017E\u0178]/gu;

export function textoParaPdf(valor) {
    return String(valor ?? '')
        .normalize('NFC')
        .replace(/\r\n?/g, '\n')
        .replace(/[^\S\n]/g, ' ')
        .replace(FORA_DO_ALFABETO, '')
        .replace(/ {2,}/g, ' ')
        .replace(/ +([.,;:!?])/g, '$1')
        .trim();
}

function formatarQuantidade(quantidade) {
    return quantidade.toLocaleString('pt-BR', { maximumFractionDigits: 3 });
}

// Página, fontes e blocos usados nos dois PDFs. `folha.y` é a altura em que o próximo bloco começa.
function abrirFolha(doc) {
    const largura = doc.internal.pageSize.getWidth();
    const altura = doc.internal.pageSize.getHeight();
    const direita = largura - MARGEM;
    const util = largura - 2 * MARGEM;
    const limite = altura - RODAPE;
    const folha = { y: MARGEM, direita, util, limite };

    folha.definirTexto = (tamanho, { cor = ESCURO, estilo = 'normal' } = {}) => {
        doc.setFont('helvetica', estilo);
        doc.setFontSize(tamanho);
        doc.setTextColor(...cor);
    };
    folha.reservar = espaco => {
        if (folha.y + espaco <= limite) return;
        doc.addPage();
        folha.y = MARGEM;
    };
    folha.escreverParagrafo = (texto, tamanho, opcoes) => {
        folha.definirTexto(tamanho, opcoes);
        const passo = tamanho * 0.45;
        for (const linha of doc.splitTextToSize(textoParaPdf(texto), util)) {
            folha.reservar(passo);
            // reservar() pode ter aberto página nova; a fonte continua valendo.
            doc.text(linha, MARGEM, folha.y + passo * 0.75);
            folha.y += passo;
        }
    };
    folha.escreverTitulo = texto => {
        folha.definirTexto(10, { estilo: 'bold' });
        const linhas = doc.splitTextToSize(textoParaPdf(texto), util);
        doc.text(linhas, MARGEM, folha.y + 4);
        folha.y += linhas.length * ALTURA_DA_LINHA + 1.5;
    };
    folha.desenharTabela = opcoes => {
        doc.autoTable({
            startY: folha.y,
            margin: { left: MARGEM, right: MARGEM, top: MARGEM, bottom: RODAPE },
            theme: 'plain',
            rowPageBreak: 'avoid',
            styles: { font: 'helvetica', fontSize: 9, cellPadding: 1.4, textColor: ESCURO, lineColor: LINHA, lineWidth: { bottom: 0.2 } },
            headStyles: { fillColor: ESCURO, textColor: DOURADO_CLARO, fontStyle: 'bold' },
            ...opcoes
        });
        folha.y = doc.lastAutoTable.finalY;
    };
    // Cabeçalho: logotipo de um lado, contato do outro.
    folha.desenharCabecalho = logo => {
        const alturaDoLogo = 20;
        if (logo) doc.addImage(logo, 'JPEG', MARGEM, folha.y, alturaDoLogo * (1280 / 469), alturaDoLogo);
        folha.definirTexto(11, { estilo: 'bold' });
        doc.text(EMPRESA.responsavel, direita, folha.y + 5, { align: 'right' });
        folha.definirTexto(9, { cor: CINZA });
        doc.text(`Celular e WhatsApp: ${EMPRESA.celular}`, direita, folha.y + 10.5, { align: 'right' });
        doc.text(EMPRESA.email, direita, folha.y + 15, { align: 'right' });
        folha.y += alturaDoLogo + 3;
        doc.setDrawColor(...DOURADO);
        doc.setLineWidth(0.8);
        doc.line(MARGEM, folha.y, direita, folha.y);
        folha.y += 3;
    };
    folha.desenharIdentificacao = (titulo, resumo, linhas) => {
        folha.definirTexto(9);
        const linhasDoBloco = linhas.flatMap(linha => doc.splitTextToSize(textoParaPdf(linha), util - 6));
        const alturaDoBloco = 9 + linhasDoBloco.length * ALTURA_DA_LINHA;
        doc.setFillColor(...AREIA);
        doc.roundedRect(MARGEM, folha.y, util, alturaDoBloco, 1.5, 1.5, 'F');
        folha.definirTexto(11, { estilo: 'bold' });
        doc.text(textoParaPdf(titulo), MARGEM + 3, folha.y + 5.5);
        folha.definirTexto(9, { cor: CINZA });
        doc.text(resumo, direita - 3, folha.y + 5.5, { align: 'right' });
        folha.definirTexto(9);
        if (linhasDoBloco.length > 0) {
            doc.text(linhasDoBloco, MARGEM + 3, folha.y + 10.5, { lineHeightFactor: ALTURA_DA_LINHA / (9 * 0.3528) });
        }
        folha.y += alturaDoBloco + 4;
    };
    folha.finalizar = titulo => {
        const paginas = doc.getNumberOfPages();
        for (let pagina = 1; paginas > 1 && pagina <= paginas; pagina++) {
            doc.setPage(pagina);
            folha.definirTexto(8, { cor: CINZA });
            doc.text(textoParaPdf(`${titulo} - página ${pagina} de ${paginas}`), direita, altura - 5, { align: 'right' });
        }
        doc.setProperties({ title: textoParaPdf(titulo), author: EMPRESA.nome });
        return doc;
    };
    return folha;
}

export function desenharProposta(doc, proposta, { logo = null } = {}) {
    const folha = abrirFolha(doc);
    const { direita, util, limite, definirTexto, reservar, escreverParagrafo, escreverTitulo, desenharTabela } = folha;
    const tituloDoDocumento = `${proposta.ehPedido ? 'Pedido' : 'Orçamento'} ${proposta.id}`;
    const escreverTotal = (rotulo, valor, { destaque = false } = {}) => {
        const passo = destaque ? 6 : 5;
        reservar(passo);
        definirTexto(destaque ? 10.5 : 9.5, { estilo: destaque ? 'bold' : 'normal' });
        doc.text(rotulo, MARGEM, folha.y + 3.6);
        doc.text(valor, direita, folha.y + 3.6, { align: 'right' });
        folha.y += passo;
    };

    folha.desenharCabecalho(logo);
    folha.desenharIdentificacao(
        tituloDoDocumento,
        [proposta.data && `Data: ${proposta.data}`, !proposta.ehPedido && proposta.validade && `Validade: ${proposta.validade}`]
            .filter(Boolean).join('    '),
        [`Cliente: ${proposta.cliente || 'Não informado'}`, ...(proposta.endereco ? [`Endereço: ${proposta.endereco}`] : [])]
    );

    // Resumo dos produtos, com a observação do cliente junto de cada um.
    desenharTabela({
        head: [['Produto', { content: 'Valor', styles: { halign: 'right' } }]],
        body: [
            ...proposta.produtos.map(({ titulo, observacao, total }) => [
                [textoParaPdf(titulo), textoParaPdf(observacao)].filter(Boolean).join('\n'),
                formatarMoedaDaProposta(total)
            ]),
            ...(proposta.totalAvulsos !== null ? [['Itens avulsos', formatarMoedaDaProposta(proposta.totalAvulsos)]] : [])
        ],
        columnStyles: { 1: { halign: 'right', cellWidth: 34, fontStyle: 'bold' } }
    });
    folha.y += 3;

    // Totais: o bloco inteiro fica na mesma página.
    reservar(44);
    escreverTotal('Subtotal dos produtos', formatarMoedaDaProposta(proposta.subtotal));
    if (proposta.descontoValor > 0) {
        escreverTotal(`Desconto (${String(proposta.descontoPercentual).replace('.', ',')}%)`, `- ${formatarMoedaDaProposta(proposta.descontoValor)}`);
    }
    escreverTotal('Total de produtos (pago à Filippini)', formatarMoedaDaProposta(proposta.totalProdutos), { destaque: true });
    escreverTotal('Total de instalação (pago ao instalador)', formatarMoedaDaProposta(proposta.totalInstalacao), { destaque: true });
    escreverParagrafo(
        'O valor de instalação é pago diretamente ao instalador no momento da instalação. A Filippini Cortinas não fica com nenhum % deste valor, em respeito aos nossos profissionais de instalação.',
        7.5, { cor: CINZA, estilo: 'italic' }
    );
    folha.y += 2;
    doc.setFillColor(...ESCURO);
    doc.setDrawColor(...DOURADO);
    doc.setLineWidth(0.6);
    doc.roundedRect(MARGEM, folha.y, util, 11, 1.5, 1.5, 'FD');
    definirTexto(11, { cor: DOURADO_CLARO, estilo: 'bold' });
    doc.text('VALOR TOTAL', MARGEM + 4, folha.y + 7);
    definirTexto(14, { cor: DOURADO_CLARO, estilo: 'bold' });
    doc.text(formatarMoedaDaProposta(proposta.totalGeral), direita - 4, folha.y + 7.4, { align: 'right' });
    folha.y += 15;

    // Detalhamento, só no formato detalhado.
    (proposta.detalhes || []).forEach(({ titulo, itens, subtotal }) => {
        const mostrarValores = itens.some(({ total }) => total !== null);
        // O ambiente só é dividido entre páginas quando não cabe inteiro em uma.
        reservar(Math.min(18 + itens.length * 5.2, limite - MARGEM));
        escreverTitulo(titulo);
        desenharTabela({
            head: [[
                'Código', 'Descrição', 'Cor', 'Unidade',
                { content: 'Qtd.', styles: { halign: 'right' } },
                ...(mostrarValores ? [{ content: 'Total', styles: { halign: 'right' } }] : [])
            ]],
            body: itens.map(item => [
                textoParaPdf(item.codigo),
                textoParaPdf(item.descricao),
                textoParaPdf(item.cor),
                textoParaPdf(item.unidade),
                formatarQuantidade(item.quantidade),
                ...(mostrarValores ? [formatarMoedaDaProposta(item.total)] : [])
            ]),
            styles: { font: 'helvetica', fontSize: 8, cellPadding: 1.1, textColor: ESCURO, lineColor: LINHA, lineWidth: { bottom: 0.2 }, overflow: 'linebreak' },
            headStyles: { fillColor: AREIA, textColor: ESCURO, fontStyle: 'bold' },
            columnStyles: {
                0: { cellWidth: 30 }, 2: { cellWidth: 24 }, 3: { cellWidth: 24 },
                4: { cellWidth: 14, halign: 'right' }, 5: { cellWidth: 26, halign: 'right' }
            }
        });
        if (subtotal !== null) {
            folha.y += 1;
            reservar(5);
            definirTexto(8.5, { estilo: 'bold' });
            doc.text(`Subtotal: ${formatarMoedaDaProposta(subtotal)}`, direita, folha.y + 3.4, { align: 'right' });
            folha.y += 5;
        }
        folha.y += 4;
    });

    // Condições comerciais.
    reservar(24);
    definirTexto(10, { estilo: 'bold' });
    doc.text('Condições comerciais', MARGEM, folha.y + 4);
    folha.y += 6;
    [
        ['Condição de pagamento', proposta.condicaoPagamento],
        ['Forma de pagamento', proposta.formaPagamento],
        ['Prazo de entrega', proposta.prazoEntrega],
        ['Observações', proposta.observacoes]
    ].filter(([, valor]) => valor).forEach(([rotulo, valor]) => escreverParagrafo(`${rotulo}: ${valor}`, 9));

    return folha.finalizar(tituloDoDocumento);
}

export function desenharServico(doc, servico, { logo = null } = {}) {
    const folha = abrirFolha(doc);
    const titulo = `${SERVICOS[servico.tipo].titulo} - Pedido ${servico.id}`;

    folha.desenharCabecalho(logo);
    folha.desenharIdentificacao(titulo, servico.nome ? textoParaPdf(servico.nome) : '',
        listarDadosDoServico(servico).map(([rotulo, valor]) => `${rotulo}: ${valor}`));

    servico.grupos.forEach(grupo => {
        // A cortina só é dividida entre páginas quando não cabe inteira em uma.
        folha.reservar(Math.min(20 + grupo.itens.length * 7, folha.limite - MARGEM));
        folha.escreverTitulo(grupo.titulo);
        if (grupo.itens.length > 0) {
            folha.desenharTabela({
                head: [['Código', 'Descrição', 'Cor', 'Quantidade e medida']],
                body: grupo.itens.map(({ codigo, descricao, cor, medida, observacao }) => [
                    textoParaPdf(codigo),
                    [textoParaPdf(descricao), textoParaPdf(observacao)].filter(Boolean).join('\n'),
                    textoParaPdf(cor),
                    textoParaPdf(medida)
                ]),
                headStyles: { fillColor: AREIA, textColor: ESCURO, fontStyle: 'bold' },
                columnStyles: { 0: { cellWidth: 32 }, 2: { cellWidth: 26 }, 3: { cellWidth: 48, fontStyle: 'bold' } }
            });
            folha.y += 2;
        }
        if (grupo.instrucoes) folha.escreverParagrafo(`Instruções: ${grupo.instrucoes}`, 9.5, { estilo: 'bold' });
        folha.y += 5;
    });

    return folha.finalizar(titulo);
}
