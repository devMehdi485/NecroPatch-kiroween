require 'fileutils'
require 'json'
require 'open3'
require 'rbconfig'
require 'tmpdir'

fixture = JSON.parse(File.read('../fixture.json'))
source = Dir.pwd
cases = fixture.fetch('cases').map do |scenario|
  Dir.mktmpdir do |dir|
    working = File.join(dir, 'src')
    FileUtils.cp_r(source, working)
    observations = scenario.fetch('steps').map do |input|
      out, err, status = Open3.capture3(
        RbConfig.ruby, '--', fixture.fetch('entry'),
        stdin_data: JSON.generate(input), chdir: working
      )
      value = begin
        JSON.parse(out)
      rescue JSON::ParserError
        out
      end
      {exit: status.exitstatus, output: value, stderr: err}
    end
    {case: scenario.fetch('name'), steps: observations}
  end
end
puts JSON.generate(cases)
