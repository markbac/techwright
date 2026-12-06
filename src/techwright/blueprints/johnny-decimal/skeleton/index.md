# {{name}}

Every page here has an ID, such as 11.01: the first digit is its area, the first two its category and the last two
the page. Areas are folders named for their ten categories (`10-19 Example area`) and categories are folders inside
them (`11 Example category`). Make a page with **New page** in the web editor, in a category's folder, or with
`techwright new --page note --title "Title"` in that folder: it is given the category's next ID.

## Index

```query
pages where id
order by id
show id, title, folder, status
```
