"""Filmes de exemplo para popular a vitrine.

Lista estática de demonstração: confira datas e quais filmes estão em cartaz
antes de usar de verdade. Futuramente pode ser trocada por uma integração com a API do TMDB.
"""

from models import Movie, db

SAMPLE_MOVIES = [
    {
        "title": "Vingadores: Doomsday",
        "director": "Anthony Russo e Joe Russo",
        "year": 2026,
        "genre": "Ação",
        "in_theaters": True,
        "synopsis": "Os heróis da Marvel se reúnem diante de uma nova ameaça que coloca o multiverso em risco.",
    },
    {
        "title": "Duna: Parte Três",
        "director": "Denis Villeneuve",
        "year": 2026,
        "genre": "Ficção Científica",
        "in_theaters": True,
        "synopsis": "A saga de Paul Atreides continua em Arrakis, agora com as consequências de sua ascensão ao poder.",
    },
    {
        "title": "A Odisseia",
        "director": "Christopher Nolan",
        "year": 2026,
        "genre": "Aventura",
        "synopsis": "Adaptação do poema épico de Homero sobre a longa jornada de Odisseu de volta para casa.",
    },
    {
        "title": "Toy Story 5",
        "director": "Andrew Stanton",
        "year": 2026,
        "genre": "Animação",
        "synopsis": "Woody, Buzz e a turma de brinquedos enfrentam um novo desafio: a era dos eletrônicos.",
    },
    {
        "title": "Projeto Ave Maria",
        "director": "Phil Lord e Christopher Miller",
        "year": 2026,
        "genre": "Ficção Científica",
        "synopsis": "Um professor acorda sozinho em uma nave espacial, sem memória, com a missão de salvar a Terra.",
    },
    {
        "title": "Super Mario Galaxy: O Filme",
        "director": "Aaron Horvath e Michael Jelenic",
        "year": 2026,
        "genre": "Animação",
        "synopsis": "Mario e seus amigos partem para uma aventura pelo espaço.",
    },
    {
        "title": "O Diabo Veste Prada 2",
        "director": "David Frankel",
        "year": 2026,
        "genre": "Comédia",
        "synopsis": "Miranda Priestly e Andy Sachs voltam a se cruzar no mundo da moda e do jornalismo.",
    },
    {
        "title": "Avatar: Fogo e Cinzas",
        "director": "James Cameron",
        "year": 2025,
        "genre": "Ficção Científica",
        "synopsis": "A família Sully encontra um novo clã Na'vi em Pandora, desta vez hostil.",
    },
    {
        "title": "Zootopia 2",
        "director": "Jared Bush e Byron Howard",
        "year": 2025,
        "genre": "Animação",
        "synopsis": "Judy Hopps e Nick Wilde investigam um novo caso que mexe com a cidade de Zootopia.",
    },
    {
        "title": "Wicked: Parte II",
        "director": "Jon M. Chu",
        "year": 2025,
        "genre": "Musical",
        "synopsis": "A conclusão da história de Elphaba e Glinda na Terra de Oz.",
    },
    {
        "title": "Pecadores",
        "director": "Ryan Coogler",
        "year": 2025,
        "genre": "Terror",
        "synopsis": "Dois irmãos gêmeos voltam à cidade natal para recomeçar e encontram um mal ainda maior.",
    },
    {
        "title": "Uma Batalha Após a Outra",
        "director": "Paul Thomas Anderson",
        "year": 2025,
        "genre": "Ação",
        "synopsis": "Um ex-revolucionário precisa voltar à ativa quando a filha corre perigo.",
    },
    {
        "title": "O Agente Secreto",
        "director": "Kleber Mendonça Filho",
        "year": 2025,
        "genre": "Suspense",
        "synopsis": "No Recife dos anos 1970, um homem tenta escapar de um passado que o persegue.",
    },
    {
        "title": "Frankenstein",
        "director": "Guillermo del Toro",
        "year": 2025,
        "genre": "Terror",
        "synopsis": "Nova versão do clássico de Mary Shelley sobre o cientista e a criatura que ele trouxe à vida.",
    },
    {
        "title": "Superman",
        "director": "James Gunn",
        "year": 2025,
        "genre": "Ação",
        "synopsis": "Clark Kent tenta conciliar sua herança kryptoniana com a criação humana.",
    },
    {
        "title": "F1: O Filme",
        "director": "Joseph Kosinski",
        "year": 2025,
        "genre": "Drama",
        "synopsis": "Um piloto veterano volta à Fórmula 1 para ajudar uma equipe em crise e um jovem talento.",
    },
    {
        "title": "Ainda Estou Aqui",
        "director": "Walter Salles",
        "year": 2024,
        "genre": "Drama",
        "synopsis": "Eunice Paiva reconstrói a vida da família após o desaparecimento do marido durante a ditadura.",
    },
]


def seed_movies():
    """Insere os filmes de exemplo que ainda não existem (por título + ano). Retorna quantos entraram."""
    existing = {(m.title, m.year) for m in db.session.execute(db.select(Movie)).scalars()}
    added = 0
    for data in SAMPLE_MOVIES:
        if (data["title"], data["year"]) not in existing:
            db.session.add(Movie(**data))
            added += 1
    db.session.commit()
    return added
