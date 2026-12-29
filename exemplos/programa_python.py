"""Exemplo de programa independente, sem dados fiscais."""
import sys
from datetime import date
from pathlib import Path


def apresentar(nome):
    return f"Olá, {nome}! Hoje é {date.today():%d/%m/%Y}."


if __name__ == "__main__":
    print("Python", sys.version.split()[0])
    print("Pasta de trabalho:", Path.cwd())
    nome = sys.argv[1] if len(sys.argv) > 1 else input("Seu nome: ")
    print(apresentar(nome))
