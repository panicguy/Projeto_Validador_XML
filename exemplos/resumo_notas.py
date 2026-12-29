# Recebe apenas as linhas do painel ou o último resultado.
print(f"Notas recebidas: {len(notas)}")
for nota in notas:
    numero = nota.get("numero") or "sem número"
    print(f"NF-e {numero} · {nota['status']} · {nota['situacao']}")
