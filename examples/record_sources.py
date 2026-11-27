"""Exercise record traversal and positioning without token conversion."""

from io import BytesIO, StringIO

from fortranread import FormattedSource, IOCondition, TextStreamPolicy


def acquire(source):
    source.begin()
    event = source.next_record()
    source.complete()
    return event


def main() -> None:
    stream = BytesIO(b"A\r\n\nB")
    with FormattedSource.from_stream(stream) as source:
        records = []
        while True:
            event = acquire(source)
            if event.condition is IOCondition.EOF:
                break
            assert event.condition is IOCondition.OK
            records.append(event.record.text)
        assert records == ["A", "", "B"]
        source.backspace()  # Before endfile.
        source.backspace()  # Before the last data record.
        assert acquire(source).record.text == "B"
        source.rewind()
        assert acquire(source).record.text == "A"
        print("external records:", records)
    assert not stream.closed

    with FormattedSource.internal("A\nB") as source:
        assert acquire(source).record.text == "A\nB"
        assert acquire(source).record.text == "A\nB"
        print("internal scalar preserved and restarted")

    text = StringIO("AB\r\nCD")
    with FormattedSource.from_stream(text, text_policy=TextStreamPolicy()) as source:
        assert acquire(source).record.text == "AB"
        assert acquire(source).record.text == "CD"
        print("explicit text mapping preserved")


if __name__ == "__main__":
    main()
