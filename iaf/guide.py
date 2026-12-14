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
                "Green names are occipital. By default O1, Oz and O2 are included. "
                "Plus adds a channel to the graph, the table, and the calculation. Minus takes it out. "
                "Click Channels to return to the occipital set. "
                "Together uses their mean and writes one table row for all of them. "
                "Each channel draws every included channel in its own colour and writes one table row per channel, with that channel's own IAF.",
            ),
            (
                "p",
                "The large number is the alpha peak from 7 to 14 Hz. "
                "The number beside the red line is that same large number. "
                "Lower and Higher move it. Reject skips it. Find IAF searches again. Accept adds the row. "
                "The same actions are on a click of the large number. Click the curve to place it. "
                "In Group statistics, Find IAF uses the mean of the people still included.",
            ),
            (
                "p",
                "Accept adds the row. Save can write a NumPy array, a MATLAB file, a CSV, and an image, one or several at once. "
                "In the file list, Group statistics runs every recording. Each person has a colour. "
                "Hover a line to read the participant. "
                "The Lines list beside the plot shows that colour. Click a line for Remove, Restore, or Open only this channel. "
                "Click a participant for Remove or Restore. "
                "Remove asks before that person leaves the graph and the saved table. Restore puts them back. "
                "The field then reads Group statistics and lists the people who remain.",
            ),
            ("h", "FAQ"),
            ("q", "How is the curve calculated?"),
            (
                "a",
                "Welch spectrum: 4 s Hamming windows, 50% overlap, then averaged, from 2 to 30 Hz. "
                "Together draws the mean of the selected channels and keeps one row of statistics. "
                "Each channel draws them separately and keeps one row of statistics per channel.",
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
                "On one recording, blue is the left occipital spectrum and orange is the right. "
                "With Each channel, every channel has its own colour. "
                "The dark line is the mean. The red line marks the large number and turns green after Accept. "
                "In Group statistics each participant has a different colour. Grey dots are other peaks.",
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
                "Os nomes a verde são occipitais. Por defeito entram O1, Oz e O2. "
                "O mais acrescenta um canal ao gráfico, à tabela e ao cálculo. O menos retira-o. "
                "Clique em Channels para voltar ao conjunto occipital. "
                "Together usa a média e grava uma linha na tabela para todos. "
                "Each channel desenha cada canal incluído com a sua cor e grava uma linha por canal, com o IAF desse canal.",
            ),
            (
                "p",
                "O número grande é o pico alfa entre 7 e 14 Hz. "
                "O número ao lado da linha vermelha é esse mesmo número grande. "
                "Lower e Higher deslocam-no. Reject ignora-o. Find IAF procura de novo. Accept acrescenta a linha. "
                "As mesmas ações estão num clique no número grande. Clique na curva para o marcar. "
                "Em Group statistics, Find IAF usa a média de quem ainda está incluído.",
            ),
            (
                "p",
                "Accept acrescenta a linha. Save pode gravar um array NumPy, um ficheiro MATLAB, um CSV e uma imagem, um ou vários de cada vez. "
                "Na lista de ficheiros, Group statistics analisa todas as gravações. Cada pessoa tem uma cor. "
                "Passe o rato sobre uma linha para ver o participante. "
                "A lista Lines ao lado do gráfico mostra essa cor. Clique num participante para Remove ou Restore. "
                "Remove pergunta antes de a pessoa sair do gráfico e da tabela gravada. Restore volta a incluí-la. "
                "O campo passa a dizer Group statistics e lista quem permanece.",
            ),
            ("h", "Perguntas frequentes"),
            ("q", "Como é calculada a curva?"),
            (
                "a",
                "Espectro de Welch: janelas de 4 s (Hamming), sobreposição de 50%, depois a média, de 2 a 30 Hz. "
                "Together desenha a média dos canais selecionados. Each channel desenha-os em separado.",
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
                "Numa gravação, azul é o occipital esquerdo e laranja o direito. "
                "Com Each channel, cada canal tem a sua cor. "
                "A linha escura é a média. A linha vermelha marca o número grande e fica verde depois de Accept. "
                "Em Group statistics cada participante tem uma cor diferente. Os pontos cinzentos são outros picos.",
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
