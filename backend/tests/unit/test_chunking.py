import itertools

from app.rag.chunking import chunk_blocks, split_sentences
from app.rag.parsing import Block


def chunk(blocks, max_chars=200, overlap_chars=0):
    return chunk_blocks(blocks, max_chars=max_chars, overlap_chars=overlap_chars)


def test_split_sentences():
    assert split_sentences("Dr. Lee agreed. See e.g. Sec. 4.1 for more! Really? Yes") == [
        "Dr. Lee agreed.",
        "See e.g. Sec. 4.1 for more!",
        "Really?",
        "Yes",
    ]
    assert split_sentences("هل هذا صحيح؟ نعم. شكرا") == ["هل هذا صحيح؟", "نعم.", "شكرا"]


def test_sentences_are_never_cut():
    sentences = [f"This is sentence number {n} of the policy." for n in range(40)]
    chunks = chunk([Block(" ".join(sentences))])
    assert len(chunks) > 5
    assert all(len(c.content) <= 200 for c in chunks)
    assert [s for c in chunks for s in split_sentences(c.content)] == sentences


def test_overlap_repeats_whole_sentences():
    sentences = [f"This is sentence number {n} of the policy." for n in range(12)]
    chunks = chunk([Block(" ".join(sentences))], overlap_chars=60)
    for before, after in itertools.pairwise(chunks):
        assert split_sentences(before.content)[-1] == split_sentences(after.content)[0]
    assert all(len(c.content) <= 200 for c in chunks)


def test_no_leftover_chunk_made_only_of_overlap():
    sentences = [f"This is sentence number {n} of the policy." for n in range(4)]
    chunks = chunk([Block(" ".join(sentences))], overlap_chars=100)
    assert sum(sentences[-1] in c.content for c in chunks) == 1


def test_section_path():
    chunks = chunk(
        [
            Block("4. Claims", heading_level=1),
            Block("4.1. Names", heading_level=2),
            Block("Text about names."),
            Block("5. Header", heading_level=1),
            Block("Text about headers."),
        ]
    )
    assert [(c.section, c.content) for c in chunks] == [
        # "4. Claims" alone would be a passage without information.
        ("4. Claims › 4.1. Names", "4.1. Names\nText about names."),
        ("5. Header", "5. Header\nText about headers."),
    ]


def test_heading_without_a_subheading_is_kept():
    chunks = chunk(
        [
            Block("4. Claims", heading_level=1),
            Block("5. Header", heading_level=1),
            Block("6. End", heading_level=1),
        ]
    )
    assert [c.content for c in chunks] == ["4. Claims", "5. Header", "6. End"]


def test_section_number_is_not_filed_under_the_wrong_parent():
    chunks = chunk(
        [
            Block("10. Registries", heading_level=1),
            Block("10.1. First", heading_level=2),
            Block("Text."),
            Block("10.2.1. Contents", heading_level=3),
            Block("More text."),
        ]
    )
    assert chunks[-1].section == "10. Registries › 10.2.1. Contents"


def test_chunks_do_not_mix_pages():
    chunks = chunk([Block("On page one.", page=1), Block("On page two.", page=2)])
    assert [(c.page, c.content) for c in chunks] == [(1, "On page one."), (2, "On page two.")]


def test_sentence_across_pages_is_cited_where_it_starts():
    chunks = chunk([Block("The limit is", page=1), Block("thirty days. Next rule.", page=2)])
    assert [(c.page, c.content) for c in chunks] == [
        (1, "The limit is thirty days."),
        (2, "Next rule."),
    ]


def test_text_without_punctuation_is_split_between_words():
    chunks = chunk([Block("word " * 200)])
    assert all(len(c.content) <= 200 for c in chunks)
    assert " ".join(c.content for c in chunks).split() == ["word"] * 200
    assert len(chunk([Block("x" * 450)])) == 3


def test_empty_input():
    assert chunk([]) == []
