# Uso, con el entorno virtual activado: make [all|html|markdown|clean]
SPHINX = python -m sphinx

.PHONY: all html markdown clean

all: html markdown

html markdown:
	$(SPHINX) -M $@ . _build

clean:
	$(SPHINX) -M clean . _build
	rm -rf api
