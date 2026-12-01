# f3dsx — DualSense como controle Xbox no Windows

Lê um DualSense (ou DualSense Edge) via USB ou Bluetooth e cria um **controle Xbox 360 virtual** com o driver ViGEmBus. Jogos e o Windows enxergam um controle XInput comum.

- Botões, D-pad, analógicos (com deadzone radial) e gatilhos analógicos
- Vibração do jogo repassada aos motores do DualSense
- Os LEDs de jogador mostram o slot XInput (1–4); a lightbar tem cor configurável
- Reconexão automática

## Instalação (Windows 11)

1. **Python 3.9+** (python.org, marque "Add to PATH").
2. **Driver ViGEmBus**: baixe o instalador `ViGEmBus_x.x.x_x64_x86_arm64.exe` em
   <https://github.com/nefarius/ViGEmBus/releases> e reinicie se for pedido.
   (O `pip install vgamepad` também costuma oferecer a instalação dele.)
3. Dependências:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   > Não instale o pacote `hid` junto com o `hidapi`: os dois usam `import hid` e entram em conflito.

## Uso

```powershell
py -m f3dsx
```

Opções:

| Opção | Descrição |
|---|---|
| `--deadzone 0.08` | deadzone dos analógicos (0 a 0.9, padrão 0.05) |
| `--rumble-scale 0.5` | intensidade da vibração (0 a 1) |
| `--no-rumble` | desativa a vibração |
| `--color 255,0,0` ou `--color FF0000` | cor da lightbar |
| `-v` | log detalhado |

Para conferir, abra `joy.cpl` (Win+R): deve aparecer um "Controller (XBOX 360 For Windows)".

## Mapeamento

| DualSense | Xbox |
|---|---|
| ✕ / ○ / □ / △ | A / B / X / Y |
| L1 / R1 | LB / RB |
| L2 / R2 | LT / RT (analógicos) |
| L3 / R3 | LS / RS |
| Options | Start (Menu) |
| Create / clique no touchpad | Back (View) |
| PS | Guide |

## Entrada duplicada

O jogo continua vendo o DualSense original **e** o Xbox virtual, o que pode gerar comandos em dobro. Para resolver:

- **HidHide** (<https://github.com/nefarius/HidHide/releases>): esconda o DualSense e coloque o `python.exe` da venv na lista de aplicativos permitidos.
- **Steam**: desative o "PlayStation Configuration Support" ou o Steam Input no jogo, para o Steam não remapear o controle por conta própria.

## Gerar um .exe (opcional)

```powershell
pip install pyinstaller
pyinstaller --onefile --name f3dsx run.py
```

O driver ViGEmBus continua sendo necessário na máquina de destino.

## Testes

A parte de protocolo e mapeamento não depende de hardware e roda em qualquer SO:

```
python -m unittest
```

## Observações

- O projeto ViGEmBus foi descontinuado pelo autor, mas o driver segue funcionando no Windows 11 e é o que o DS4Windows e outras ferramentas usam.
- Recursos exclusivos do DualSense (gatilhos adaptativos, giroscópio, touchpad como mouse) não existem no Xbox 360 e não são repassados.
