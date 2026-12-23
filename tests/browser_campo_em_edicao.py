"""Teste de navegador: o que está sendo digitado não some quando o banco responde.

Usa o Firebase simulado e o catálogo do browser_lancamento.py (porta TEST_PORT, padrão 4178), com a opção
de demora nas escritas: no banco real, a resposta de uma gravação chega enquanto a pessoa já está no
próximo campo.
"""
import sys

from browser_lancamento import MOCK, abrir_sistema, documento, esperar_foco, lancar, sync_playwright

ID = "ORC-02"
# Campos de texto do orçamento: (aba, campo, primeira parte, segunda parte, grupo e valor gravado).
CAMPOS = [
    (1, "nomeCliente", "Ana ", "Souza", "infoGerais", "Ana Souza"),
    (1, "enderecoCliente", "Rua das ", "Acácias, 10", "infoGerais", "Rua das Acácias, 10"),
    (1, "celularCliente", "(11) 9876", "5-4321", "infoGerais", "5511987654321"),
    (1, "prazoEntrega", "30 dias", " úteis", "infoGerais", "30 dias úteis"),
    (1, "nomeComissionado", "Bia ", "Arquiteta", "infoGerais", "Bia Arquiteta"),
    (1, "celularComissionado", "(11) 9111", "1-2222", "infoGerais", "5511911112222"),
    (1, "percentualComissao", "7", ",5", "infoComercial", 7.5),
    (1, "observacaoFollowUp", "Ligar ", "na sexta", "infoGerais", "Ligar na sexta"),
    (1, "nomeCostureira", "Dona ", "Maria", "infoGerais", "Dona Maria"),
    (1, "enderecoCostureira", "Rua B, ", "20", "infoGerais", "Rua B, 20"),
    (1, "nomeInstalador", "Seu ", "Jorge", "infoGerais", "Seu Jorge"),
    (1, "observacoesGerais", "Prédio ", "sem elevador", "infoGerais", "Prédio sem elevador"),
    (2, "descontoGlobal", "1", "2", "infoComercial", 12),
    (2, "observacoesComerciais", "Frete ", "incluso", "infoComercial", "Frete incluso"),
]


def valor(page, campo):
    return page.locator(f"#{campo}").input_value()


def outro_aparelho(page, mudar, orcamento_id=ID):
    """Grava direto no banco, como outro aparelho; o listener avisa esta tela na hora."""
    atual = documento(page, orcamento_id)
    mudar(atual)
    page.evaluate(f"([id, dados]) => {MOCK}.escreverDiretamente('orcamentos', id, dados)", [orcamento_id, atual])


def info(**campos):
    return lambda orcamento: orcamento["infoGerais"].update(campos)


def atraso(page, ms, confirmacao=0):
    page.evaluate(f"([ms, confirmacao]) => {MOCK}.definirAtrasoDeEscrita(ms, confirmacao)", [ms, confirmacao])


def aba(page, numero):
    page.locator(f"#btn-tab-{numero}").click()
    if numero == 1:
        page.evaluate("document.getElementById('maisDadosOrcamento').open = true")


def esperar_gravado(page, grupo, campo, esperado):
    page.wait_for_function(
        f"([id, grupo, campo, esperado]) => {MOCK}.lerDiretamente('orcamentos', id)[grupo]?.[campo] === esperado",
        arg=[ID, grupo, campo, esperado], timeout=4000)


def digitar_do_zero(page, campo, texto):
    page.locator(f"#{campo}").focus()
    page.keyboard.press("Control+A")
    page.keyboard.type(texto)


# --- Cenários ---

def nome_e_celular_em_seguida(page):
    """O caso visto em produção: o celular digitado logo depois do nome sumia da tela e não era gravado."""
    aba(page, 1)
    atraso(page, 150)
    digitar_do_zero(page, "nomeCliente", "Cliente Apressado")
    page.locator("#celularCliente").click()
    page.keyboard.type("(11) 98765-4321", delay=25)
    assert valor(page, "celularCliente") == "(11) 98765-4321", valor(page, "celularCliente")
    assert page.locator("#whatsappCliente").get_attribute("href") == "https://wa.me/5511987654321"
    page.keyboard.press("Tab")
    esperar_gravado(page, "infoGerais", "celularCliente", "5511987654321")
    assert documento(page, ID)["infoGerais"]["nomeCliente"] == "Cliente Apressado"


def cada_campo_resiste_a_uma_resposta(page):
    falhas = []
    for indice, (numero, campo, inicio, fim, grupo, gravado) in enumerate(CAMPOS):
        aba(page, numero)
        digitar_do_zero(page, campo, inicio)
        outro_aparelho(page, info(dataInstalacao=f"2027-03-{indice + 1:02d}"))
        # O resto da tela acompanha o outro aparelho; só o campo em uso fica como está.
        assert valor(page, "dataInstalacao") == f"2027-03-{indice + 1:02d}"
        page.keyboard.type(fim)
        if valor(page, campo) != inicio + fim:
            falhas.append(f"{campo}: {valor(page, campo)!r}")
            continue
        page.keyboard.press("Tab")
        esperar_gravado(page, grupo, campo, gravado)
    assert not falhas, falhas


def cursor_no_meio_do_texto(page):
    aba(page, 1)
    digitar_do_zero(page, "enderecoCliente", "Rua Nova 10")
    for _ in range(3):
        page.keyboard.press("ArrowLeft")
    page.keyboard.type(",")
    outro_aparelho(page, info(nomeInstalador="Outro instalador"))
    page.keyboard.type(" n.")
    assert valor(page, "enderecoCliente") == "Rua Nova, n. 10", valor(page, "enderecoCliente")
    page.keyboard.press("Tab")


def data_pela_metade(page):
    """Data incompleta ainda não tem valor: some se o campo for reescrito com vazio."""
    aba(page, 1)
    outro_aparelho(page, info(prazoValidade=""))
    page.locator("#prazoValidade").focus()
    formato = page.evaluate("new Intl.DateTimeFormat().formatToParts(new Date(2027, 0, 25)).filter(p => p.type !== 'literal').map(p => p.type)")
    partes = {"day": "25", "month": "01", "year": "2027"}
    page.keyboard.type(partes[formato[0]])
    outro_aparelho(page, info(nomeInstalador="Mais um instalador"))
    page.keyboard.type(partes[formato[1]] + partes[formato[2]])
    page.locator("#prazoEntrega").focus()
    esperar_gravado(page, "infoGerais", "prazoValidade", "2027-01-25")


def instalacao_mantem_campo_e_cursor(page):
    aba(page, 1)
    campo = page.locator("#instalacao-Sala")
    campo.evaluate("campo => { window.__campo = campo; }")
    campo.click()
    page.keyboard.type("2")

    def novo_ambiente(orcamento):
        sala = orcamento["produtosAcabados"][0]
        quarto = {**sala, "id": "p-quarto", "ambiente": "Quarto",
                  "itens": [{**item, "id": f"q-{item['id']}", "ambiente": "Quarto"} for item in sala["itens"]]}
        orcamento["produtosAcabados"] = [quarto, sala]
    outro_aparelho(page, novo_ambiente)
    page.keyboard.type("50,00")
    assert campo.input_value() == "250,00", campo.input_value()
    assert page.evaluate("document.activeElement === window.__campo && window.__campo.isConnected"), "o campo foi recriado"
    assert page.locator("#resumoAmbientes input[data-ambiente]").evaluate_all(
        "campos => campos.map(campo => campo.dataset.ambiente)") == ["Quarto", "Sala"]
    assert page.locator("#resumoAmbientes .summary-card").count() == 3
    page.keyboard.press("Tab")
    page.wait_for_function(f"(id) => {MOCK}.lerDiretamente('orcamentos', id).valoresInstalacao.Sala === 250", arg=ID, timeout=4000)
    assert "R$ 250,00" in page.locator("#resumoAmbientes .summary-card").last.inner_text().replace("\u00a0", " ")

    # Só com o cursor no campo, sem digitar, o valor de outro aparelho aparece e o cursor continua lá.
    campo.click()
    outro_aparelho(page, lambda orcamento: orcamento["valoresInstalacao"].update(Sala=300))
    assert campo.input_value() == "300,00"
    page.keyboard.type("310")
    assert campo.input_value() == "310", campo.input_value()
    page.keyboard.press("Tab")

    # Ambiente removido em outro aparelho enquanto se digita: a tela segue o documento.
    page.locator("#instalacao-Quarto").click()
    page.keyboard.type("9")
    outro_aparelho(page, lambda orcamento: orcamento.update(produtosAcabados=orcamento["produtosAcabados"][1:]))
    assert page.locator("#instalacao-Quarto").count() == 0
    assert page.locator("#resumoAmbientes .summary-card").count() == 2


def valor_antigo_nao_volta(page):
    """Desconto digitado enquanto a instalação ainda era gravada voltava a 0 por instantes, na tela e na proposta."""
    aba(page, 2)
    digitar_do_zero(page, "descontoGlobal", "0")
    page.keyboard.press("Tab")
    aba(page, 1)
    atraso(page, 250)
    page.locator("#instalacao-Sala").click()
    page.keyboard.type("400")
    aba(page, 2)
    digitar_do_zero(page, "descontoGlobal", "5")
    page.evaluate("""() => {
        window.__vistos = new Set();
        const olhar = () => window.__vistos.add(document.getElementById('descontoGlobal').value
            + '|' + /Desconto/.test(document.getElementById('orcamentoFinal').textContent));
        olhar();
        window.__olhar = setInterval(olhar, 10);
    }""")
    # Resposta no meio da digitação: a proposta continua calculada com o desconto que está no campo.
    outro_aparelho(page, info(nomeInstalador="Durante o desconto"))
    page.wait_for_timeout(30)
    page.keyboard.press("Tab")
    esperar_gravado(page, "infoComercial", "descontoGlobal", 5)
    page.wait_for_timeout(100)
    vistos = page.evaluate("() => { clearInterval(window.__olhar); return [...window.__vistos]; }")
    assert vistos == ["5|true"], vistos
    assert documento(page, ID)["valoresInstalacao"]["Sala"] == 400


def tres_campos_em_sequencia_sao_gravados(page):
    """A resposta do primeiro campo não pode fazer o terceiro gravar o segundo com o valor antigo."""
    aba(page, 1)
    atraso(page, 300)
    digitar_do_zero(page, "nomeCliente", "Primeiro")
    digitar_do_zero(page, "enderecoCliente", "Segundo")
    page.locator("#nomeCostureira").focus()  # Sai do segundo antes da resposta do primeiro
    page.wait_for_function(f"(id) => {MOCK}.lerDiretamente('orcamentos', id).infoGerais.nomeCliente === 'Primeiro'", arg=ID)
    page.keyboard.press("Control+A")
    page.keyboard.type("Terceiro")
    page.keyboard.press("Tab")
    page.wait_for_timeout(1500)
    gravado = documento(page, ID)["infoGerais"]
    assert [gravado[c] for c in ("nomeCliente", "enderecoCliente", "nomeCostureira")] == ["Primeiro", "Segundo", "Terceiro"], gravado


def enter_nao_descarta_o_texto(page):
    """Enter não grava o nome (isso acontece ao sair do campo), então o texto ainda precisa de proteção."""
    aba(page, 1)
    digitar_do_zero(page, "nomeCliente", "Nome com Enter")
    page.keyboard.press("Enter")
    outro_aparelho(page, info(nomeInstalador="Depois do Enter"))
    assert valor(page, "nomeCliente") == "Nome com Enter", valor(page, "nomeCliente")
    page.keyboard.press("Tab")
    esperar_gravado(page, "infoGerais", "nomeCliente", "Nome com Enter")


def outro_aparelho_vale_mesmo_sem_confirmacao(page):
    """Internet lenta: a edição já apareceu na resposta local, mas o servidor ainda não confirmou."""
    aba(page, 1)
    atraso(page, 50, confirmacao=3000)
    digitar_do_zero(page, "nomeCliente", "Meu nome")
    page.keyboard.press("Tab")
    esperar_gravado(page, "infoGerais", "nomeCliente", "Meu nome")
    outro_aparelho(page, info(nomeCliente="Nome do outro aparelho"))
    assert valor(page, "nomeCliente") == "Nome do outro aparelho", valor(page, "nomeCliente")


def tela_continua_seguindo_o_banco(page):
    aba(page, 1)
    # Campo parado, com ou sem cursor, mostra o que outro aparelho gravou.
    outro_aparelho(page, info(enderecoCliente="Endereço de outro aparelho"))
    assert valor(page, "enderecoCliente") == "Endereço de outro aparelho"
    page.locator("#enderecoCliente").focus()
    outro_aparelho(page, info(enderecoCliente="Endereço corrigido"))
    assert valor(page, "enderecoCliente") == "Endereço corrigido"

    # Enter conclui a digitação: o percentual aparece formatado, como antes.
    digitar_do_zero(page, "percentualComissao", "10")
    page.keyboard.press("Enter")
    esperar_gravado(page, "infoComercial", "percentualComissao", 10)
    page.wait_for_function("document.getElementById('percentualComissao').value === '10,00'", timeout=2000)

    # Gravação recusada desfaz só o que falhou; o que está sendo digitado continua.
    atraso(page, 200)
    page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(() => false)")
    digitar_do_zero(page, "nomeCliente", "Nome recusado")
    digitar_do_zero(page, "enderecoCliente", "Rua que ")
    page.wait_for_function("document.getElementById('nomeCliente').value !== 'Nome recusado'", timeout=3000)
    page.evaluate(f"() => {MOCK}.definirRegraDeEscrita(null)")
    page.keyboard.type("fica")
    assert valor(page, "enderecoCliente") == "Rua que fica", valor(page, "enderecoCliente")
    page.keyboard.press("Tab")
    esperar_gravado(page, "infoGerais", "enderecoCliente", "Rua que fica")
    assert documento(page, ID)["infoGerais"]["nomeCliente"] != "Nome recusado"


def troca_de_orcamento_e_bloqueio(page):
    # Trocar de orçamento mostra tudo do outro, e voltar mostra tudo deste.
    aba(page, 1)
    digitar_do_zero(page, "nomeCliente", "Dono do ORC-02")
    page.locator("#seletorOrcamento").focus()
    page.locator("#seletorOrcamento").select_option("ORC-01")
    assert valor(page, "nomeCliente") == documento(page, "ORC-01")["infoGerais"]["nomeCliente"]
    page.locator("#seletorOrcamento").select_option(ID)
    assert valor(page, "nomeCliente") == "Dono do ORC-02"

    # Negociação encerrada em outro aparelho durante a digitação: vale o documento, não o texto.
    aba(page, 2)
    gravado = documento(page, ID)["infoComercial"]["descontoGlobal"]
    digitar_do_zero(page, "descontoGlobal", "9")
    # Lido na mesma hora: logo depois o Chrome tira o cursor do campo bloqueado, o que esconderia a falha.
    na_hora = page.evaluate(f"""(id) => {{
        const campo = document.getElementById('descontoGlobal');
        {MOCK}.escreverDiretamente('orcamentos', id, {{ ...{MOCK}.lerDiretamente('orcamentos', id), statusDocumento: 'perdido' }});
        return [campo.disabled, campo.value];
    }}""", ID)
    assert na_hora == [True, str(gravado)], na_hora
    outro_aparelho(page, lambda orcamento: orcamento.update(statusDocumento="orcamento"))

    # Orçamento excluído em outro aparelho durante a digitação: o texto não passa para o que ficou na tela.
    aba(page, 1)
    antes = documento(page, "ORC-01")
    digitar_do_zero(page, "nomeCliente", "Texto do excluído")
    page.evaluate(f"(id) => {MOCK}.excluirDiretamente('orcamentos', id)", ID)
    assert page.locator("#orcamentoId").inner_text() == "ORC-01"
    assert valor(page, "nomeCliente") == antes["infoGerais"]["nomeCliente"]
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    assert documento(page, "ORC-01")["infoGerais"]["nomeCliente"] == antes["infoGerais"]["nomeCliente"]


CENARIOS = [
    nome_e_celular_em_seguida, cada_campo_resiste_a_uma_resposta, cursor_no_meio_do_texto, data_pela_metade,
    instalacao_mantem_campo_e_cursor, valor_antigo_nao_volta, tres_campos_em_sequencia_sao_gravados,
    enter_nao_descarta_o_texto, outro_aparelho_vale_mesmo_sem_confirmacao, tela_continua_seguindo_o_banco,
    troca_de_orcamento_e_bloqueio,
]


def main():
    erros, falhas = [], []
    with sync_playwright() as playwright:
        browser, page = abrir_sistema(playwright, erros)
        page.on("dialog", lambda dialogo: dialogo.accept())  # Recalcular os itens com a nova comissão
        page.locator("#btn-novo-orcamento").click()
        esperar_foco(page, "nomeCliente")
        page.locator("#nomeProdutoAcabado").fill("Cortina Wave")
        page.locator("#ambienteProdutoAcabado").fill("Sala")
        page.locator("#ambienteProdutoAcabado").press("Enter")
        lancar(page, "VOIL-01", 7.5)
        page.keyboard.press("Escape")
        page.locator("#modalAdicionarItem").wait_for(state="hidden")

        for cenario in CENARIOS:
            try:
                cenario(page)
            except Exception as erro:  # Mostra todos os cenários com problema de uma vez
                falhas.append(f"{cenario.__name__}: {str(erro).strip().splitlines()[0][:200] if str(erro).strip() else type(erro).__name__}")
            page.evaluate(f"() => {{ {MOCK}.definirAtrasoDeEscrita(0); {MOCK}.definirRegraDeEscrita(null); }}")
            page.wait_for_timeout(700)
        browser.close()

    for falha in falhas:
        print("FALHOU", falha)
    assert erros == [], erros
    if falhas:
        sys.exit(1)
    print(f"Teste do campo em edição passou: {len(CENARIOS)} cenários validados.")


if __name__ == "__main__":
    main()
