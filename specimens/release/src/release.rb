require 'json'

request = JSON.parse(STDIN.read)
manifest = request.fetch('channel') == 'stable' ? 'stable.txt' : 'preview.txt'
puts JSON.generate({ 'available' => File.exists?(manifest) })
