"""Filmes de exemplo para popular a vitrine.

Livros não entram aqui: eles são importados pela busca do Open Library na própria tela.

Lista estática de demonstração: confira datas e quais filmes estão em cartaz
antes de usar de verdade. Futuramente pode ser trocada por uma integração com a API do TMDB.
"""

from models import Work, db

SAMPLE_MOVIES = [
    {
        "title": "Vingadores: Doomsday",
        "creator": "Anthony Russo e Joe Russo",
        "year": 2026,
        "genre": "Ação",
        "in_theaters": True,
        "synopsis": "Os heróis da Marvel se reúnem diante de uma nova ameaça que coloca o multiverso em risco.",
    },
    {
        "title": "Duna: Parte Três",
        "creator": "Denis Villeneuve",
        "year": 2026,
        "genre": "Ficção Científica",
        "in_theaters": True,
        "synopsis": "A saga de Paul Atreides continua em Arrakis, agora com as consequências de sua ascensão ao poder.",
    },
    {
        "title": "A Odisseia",
        "creator": "Christopher Nolan",
        "year": 2026,
        "genre": "Aventura",
        "synopsis": "Adaptação do poema épico de Homero sobre a longa jornada de Odisseu de volta para casa.",
    },
    {
        "title": "Toy Story 5",
        "creator": "Andrew Stanton",
        "year": 2026,
        "genre": "Animação",
        "synopsis": "Woody, Buzz e a turma de brinquedos enfrentam um novo desafio: a era dos eletrônicos.",
    },
    {
        "title": "Projeto Ave Maria",
        "creator": "Phil Lord e Christopher Miller",
        "year": 2026,
        "genre": "Ficção Científica",
        "synopsis": "Um professor acorda sozinho em uma nave espacial, sem memória, com a missão de salvar a Terra.",
    },
    {
        "title": "Super Mario Galaxy: O Filme",
        "creator": "Aaron Horvath e Michael Jelenic",
        "year": 2026,
        "genre": "Animação",
        "synopsis": "Mario e seus amigos partem para uma aventura pelo espaço.",
    },
    {
        "title": "O Diabo Veste Prada 2",
        "creator": "David Frankel",
        "year": 2026,
        "genre": "Comédia",
        "synopsis": "Miranda Priestly e Andy Sachs voltam a se cruzar no mundo da moda e do jornalismo.",
    },
    {
        "title": "Avatar: Fogo e Cinzas",
        "creator": "James Cameron",
        "year": 2025,
        "genre": "Ficção Científica",
        "synopsis": "A família Sully encontra um novo clã Na'vi em Pandora, desta vez hostil.",
    },
    {
        "title": "Zootopia 2",
        "creator": "Jared Bush e Byron Howard",
        "year": 2025,
        "genre": "Animação",
        "synopsis": "Judy Hopps e Nick Wilde investigam um novo caso que mexe com a cidade de Zootopia.",
    },
    {
        "title": "Wicked: Parte II",
        "creator": "Jon M. Chu",
        "year": 2025,
        "genre": "Musical",
        "synopsis": "A conclusão da história de Elphaba e Glinda na Terra de Oz.",
    },
    {
        "title": "Pecadores",
        "creator": "Ryan Coogler",
        "year": 2025,
        "genre": "Terror",
        "synopsis": "Dois irmãos gêmeos voltam à cidade natal para recomeçar e encontram um mal ainda maior.",
    },
    {
        "title": "Uma Batalha Após a Outra",
        "creator": "Paul Thomas Anderson",
        "year": 2025,
        "genre": "Ação",
        "synopsis": "Um ex-revolucionário precisa voltar à ativa quando a filha corre perigo.",
    },
    {
        "title": "O Agente Secreto",
        "creator": "Kleber Mendonça Filho",
        "year": 2025,
        "genre": "Suspense",
        "synopsis": "No Recife dos anos 1970, um homem tenta escapar de um passado que o persegue.",
    },
    {
        "title": "Frankenstein",
        "creator": "Guillermo del Toro",
        "year": 2025,
        "genre": "Terror",
        "synopsis": "Nova versão do clássico de Mary Shelley sobre o cientista e a criatura que ele trouxe à vida.",
    },
    {
        "title": "Superman",
        "creator": "James Gunn",
        "year": 2025,
        "genre": "Ação",
        "synopsis": "Clark Kent tenta conciliar sua herança kryptoniana com a criação humana.",
    },
    {
        "title": "F1: O Filme",
        "creator": "Joseph Kosinski",
        "year": 2025,
        "genre": "Drama",
        "synopsis": "Um piloto veterano volta à Fórmula 1 para ajudar uma equipe em crise e um jovem talento.",
    },
    {
        "title": "Ainda Estou Aqui",
        "creator": "Walter Salles",
        "year": 2024,
        "genre": "Drama",
        "synopsis": "Eunice Paiva reconstrói a vida da família após o desaparecimento do marido durante a ditadura.",
    },
]


def seed_works():
    """Insere os filmes de exemplo que ainda não existem (por tipo + título + ano). Retorna quantos entraram."""
    existing = {
        (w.title, w.year)
        for w in db.session.execute(db.select(Work).where(Work.kind == "movie")).scalars()
    }
    added = 0
    for data in SAMPLE_MOVIES:
        if (data["title"], data["year"]) not in existing:
            db.session.add(Work(kind="movie", **data))
            added += 1
    db.session.commit()
    return added
