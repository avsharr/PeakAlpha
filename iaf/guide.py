"""Short How to use and FAQ, in English and Portuguese."""

GUIDE = {
    "en": {
        "title": "How to use",
        "blocks": [
            ("h", "How to use"),
            (
                "p",
                "Open a file or a folder. The name is taken from the file. "
                "If the file name has no id, the folder name is used as the participant.",
            ),
            (
                "p",
                "Green channels are occipital and start selected. "
                "Change the selection and the IAF updates on its own.",
            ),
            (
                "p",
                "The large number is the alpha peak from 7 to 14 Hz. "
                "Lower and Higher move it. Reject skips it. Click the curve to place it.",
            ),
            (
                "p",
                "Accept adds the row. Export saves the figure, a JSON file, and a CSV with the channels. "
                "In the file list, Process the whole folder runs every recording and shows each person plus the mean. Export then saves that table.",
            ),
            ("h", "FAQ"),
            ("q", "How is the curve calculated?"),
            (
                "a",
                "Welch spectrum: 4 s Hamming windows, 50% overlap, then averaged, from 2 to 30 Hz. "
                "The dark line is the mean of the selected channels.",
            ),
            ("q", "What is Peak?"),
            (
                "a",
                "The strongest peak between 7 and 14 Hz, after a light 1 Hz smooth. This is the default.",
            ),
            ("q", "What is CoG?"),
            (
                "a",
                "The balance point of the power within ±2 Hz of that peak. "
                "A sloping background is removed first. Use it when the bump is wide or flat.",
            ),
            ("q", "What do the colours mean?"),
            (
                "a",
                "Blue is the left occipital spectrum, orange is the right. "
                "The dark line is your selection. The red line is the current IAF and turns green after Accept. "
                "Grey dots are other peaks.",
            ),
            ("q", "What do Clear, Weak, and Unstable mean?"),
            (
                "a",
                "Clear: the peak is at least 1.5× the nearby background, and the two halves of the recording "
                "agree within 1 Hz. Weak: the peak is small. Unstable: the halves differ by more than 1 Hz. "
                "Mismatch: the value is far from both occipital sides.",
            ),
            ("q", "What do Lower and Higher do?"),
            (
                "a",
                "They move to the nearest peak on that side. "
                "If there is only one bump, the marker steps by 0.5 Hz, and you can step back.",
            ),
            ("q", "What does Reject do?"),
            (
                "a",
                "It skips about ±1 Hz around this peak and takes the next one. "
                "If nothing is left, the line is removed.",
            ),
            ("q", "What are the Left and Right numbers?"),
            (
                "a",
                "IAF from the occipital channels on each side. "
                "Set Side to the affected hemisphere and that row is marked.",
            ),
            ("q", "Which channels are saved?"),
            (
                "a",
                "The table stores the channels used for the main IAF. "
                "The CSV also stores the left and right channels.",
            ),
        ],
    },
    "pt": {
        "title": "Como usar",
        "blocks": [
            ("h", "Como usar"),
            (
                "p",
                "Abra um ficheiro ou uma pasta. O nome vem do ficheiro. "
                "Se o ficheiro não tiver identificação, o nome da pasta fica como participante.",
            ),
            (
                "p",
                "Os canais a verde são occipitais e começam selecionados. "
                "Se mudar a seleção, o IAF atualiza-se sozinho.",
            ),
            (
                "p",
                "O número grande é o pico alfa entre 7 e 14 Hz. "
                "Lower e Higher deslocam-no. Reject ignora-o. Clique na curva para o marcar.",
            ),
            (
                "p",
                "Accept acrescenta a linha. Export grava a figura, um JSON e um CSV com os canais. "
                "Na lista de ficheiros, Process the whole folder analisa todas as gravações e mostra cada pessoa e a média. Export grava essa tabela.",
            ),
            ("h", "Perguntas frequentes"),
            ("q", "Como é calculada a curva?"),
            (
                "a",
                "Espectro de Welch: janelas de 4 s (Hamming), sobreposição de 50%, depois a média, de 2 a 30 Hz. "
                "A linha escura é a média dos canais selecionados.",
            ),
            ("q", "O que é Peak?"),
            (
                "a",
                "O pico mais alto entre 7 e 14 Hz, depois de um ligeiro alisamento de 1 Hz. É a opção por defeito.",
            ),
            ("q", "O que é CoG?"),
            (
                "a",
                "O centro de gravidade da potência a ±2 Hz desse pico. "
                "O fundo inclinado é retirado primeiro. Use quando o pico é largo ou achatado.",
            ),
            ("q", "O que significam as cores?"),
            (
                "a",
                "Azul é o occipital esquerdo, laranja o direito. "
                "A linha escura é a sua seleção. A linha vermelha é o IAF atual e fica verde depois de Accept. "
                "Os pontos cinzentos são outros picos.",
            ),
            ("q", "O que significam Clear, Weak e Unstable?"),
            (
                "a",
                "Clear: o pico tem pelo menos 1,5× o fundo próximo e as duas metades do registo concordam dentro de 1 Hz. "
                "Weak: o pico é pequeno. Unstable: as metades diferem mais de 1 Hz. "
                "Mismatch: o valor está longe dos dois lados occipitais.",
            ),
            ("q", "O que fazem Lower e Higher?"),
            (
                "a",
                "Passam para o pico mais próximo desse lado. "
                "Se só houver uma elevação, a marca anda 0,5 Hz e pode voltar atrás.",
            ),
            ("q", "O que faz Reject?"),
            (
                "a",
                "Ignora cerca de ±1 Hz à volta deste pico e escolhe o seguinte. "
                "Se não houver outro, a linha desaparece.",
            ),
            ("q", "O que são os números Left e Right?"),
            (
                "a",
                "O IAF dos canais occipitais de cada lado. "
                "Em Side indique o hemisfério afetado e essa linha fica marcada.",
            ),
            ("q", "Que canais ficam gravados?"),
            (
                "a",
                "A tabela guarda os canais do IAF principal. "
                "O CSV guarda também os canais da esquerda e da direita.",
            ),
        ],
    },
}
