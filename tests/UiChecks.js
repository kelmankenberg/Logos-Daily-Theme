.pragma library

function check(condition, message) {
  if (!condition) throw new Error(message)
}

function find(item, predicate, visited) {
  visited = visited || []
  if (!item || visited.indexOf(item) !== -1) return null
  visited.push(item)
  if (predicate(item)) return item
  var objects = item.data ? Array.from(item.data) : []
  if (item.contentItem) {
    if (item.contentItem.length !== undefined) objects = objects.concat(Array.from(item.contentItem))
    else objects.push(item.contentItem)
  }
  for (var i = 0; i < objects.length; i++) {
    var found = find(objects[i], predicate, visited)
    if (found) return found
  }
  return null
}
