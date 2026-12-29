import sys

if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    if "--autoteste" in sys.argv:
        from validador.autoteste import executar
    else:
        from validador.ui import executar
    sys.exit(executar())
