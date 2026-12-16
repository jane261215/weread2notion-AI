from weread2notion.douban import normalize_interest


def test_normalize_book_interest_keeps_short_comment_separate():
    row = normalize_interest(
        {
            "status": "done",
            "create_time": "2024-01-02 03:04:05",
            "comment": "短评内容",
            "rating": None,
            "subject": {
                "id": "123",
                "title": "测试书名",
                "author": ["作者甲", "作者乙"],
                "cover_url": "https://img.example/book.jpg",
                "url": "https://book.douban.com/subject/123/",
            },
        },
        "book",
    )
    assert row["名称"] == "测试书名"
    assert row["作者/导演/艺人"] == "作者甲、作者乙"
    assert row["内容类型"] == "书籍"
    assert row["状态"] == "读过"
    assert row["短评"] == "短评内容"
    assert row["评分"] is None
    assert row["豆瓣ID"] == "123"
    assert row["封面图片URL"] == "https://img.example/book.jpg"
    assert "长评" in row["来源说明"]


def test_normalize_movie_interest_maps_directors_rating_and_status():
    row = normalize_interest(
        {
            "status": "mark",
            "create_time": "2025-03-04 10:00:00",
            "comment": "",
            "rating": {"value": 8.5},
            "subject": {
                "id": 456,
                "title": "测试电影",
                "directors": ["导演甲"],
                "actors": ["演员甲"],
                "pic": {"normal": "https://img.example/movie.jpg"},
                "url": "https://movie.douban.com/subject/456/",
            },
        },
        "movie",
    )
    assert row["名称"] == "测试电影"
    assert row["作者/导演/艺人"] == "导演甲"
    assert row["内容类型"] == "电影"
    assert row["状态"] == "想看"
    assert row["评分"] == 8.5
    assert row["豆瓣ID"] == "456"
    assert row["封面图片URL"] == "https://img.example/movie.jpg"


def test_normalize_rejects_missing_subject_id():
    try:
        normalize_interest({"subject": {"title": "无ID"}}, "book")
    except ValueError as exc:
        assert "ID" in str(exc)
    else:
        raise AssertionError("missing subject ID must fail closed")
